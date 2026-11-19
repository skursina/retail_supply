import logging
from dataclasses import dataclass, field
from typing import Dict, Any

import yaml
from django.db import transaction

from products.models import (
    Category, Parameter, Product, ProductInfo, ProductParameter,
)
from users.models import Shop

from .exceptions import InvalidYamlError, ImportValidationError

logger = logging.getLogger(__name__)


@dataclass
class ImportStats:
    """Статистика одного импорта — возвращается в view и логируется."""

    shop_name: str = ''
    categories_created: int = 0
    categories_linked: int = 0
    products_created: int = 0
    products_reused: int = 0
    product_infos_created: int = 0
    product_infos_updated: int = 0
    product_infos_deactivated: int = 0
    parameters_created: int = 0
    warnings: list = field(default_factory=list)

    def as_dict(self) -> dict:
        return self.__dict__


# ---------- парсинг и валидация ----------

REQUIRED_TOP_KEYS = ('shop', 'categories', 'goods')
REQUIRED_GOODS_KEYS = ('id', 'category', 'name', 'price', 'price_rrc', 'quantity')


def parse_yaml(stream) -> Dict[str, Any]:
    """
    Парсит YAML-строку/поток байт в dict с базовой валидацией структуры.
    Использует SafeLoader — критично для безопасности (не исполняет
    произвольные python-объекты из YAML).
    """

    try:
        data = yaml.load(stream, Loader=yaml.SafeLoader)
    except yaml.YAMLError as exc:
        raise InvalidYamlError(f'Ошибка парсинга YAML: {exc}') from exc

    if not isinstance(data, dict):
        raise InvalidYamlError('Корневой элемент YAML должен быть словарём.')

    missing = [k for k in REQUIRED_TOP_KEYS if k not in data]
    if missing:
        raise ImportValidationError(
            f'В YAML отсутствуют обязательные ключи: {", ".join(missing)}'
        )
    return data


def validate_good(item: dict, idx: int) -> None:
    missing = [k for k in REQUIRED_GOODS_KEYS if k not in item]
    if missing:
        raise ImportValidationError(
            f'Товар #{idx} (id={item.get("id")}): отсутствуют поля {", ".join(missing)}'
        )
    if not isinstance(item.get('parameters'), dict) or not item['parameters']:
        raise ImportValidationError(
            f'Товар #{idx} (id={item.get("id")}): поле parameters '
            f'должно быть непустым словарём.'
        )
    for key in ('price', 'price_rrc', 'quantity'):
        if not isinstance(item[key], int) or item[key] < 0:
            raise ImportValidationError(
                f'Товар #{idx} (id={item.get("id")}): поле {key} '
                f'должно быть неотрицательным целым.'
            )


# ---------- основной сервис ----------

@transaction.atomic
def import_products(shop_user, data: dict) -> ImportStats:
    """
    Импортирует прайс в БД в рамках одной транзакции.
    Возвращает статистику.

    :param shop_user: User типа 'shop'
    :param data: распарсенный YAML (dict)
    :raises ImportValidationError: при ошибках валидации данных
    """

    stats = ImportStats(shop_name=data['shop'])

    # 1. Магазин — привязан к пользователю, который импортирует
    shop, _ = Shop.objects.get_or_create(
        user=shop_user,
        defaults={'name': data['shop']},
    )
    # Обновляем имя, если поставщик переименовал магазин в YAML
    if shop.name != data['shop']:
        shop.name = data['shop']
        shop.save(update_fields=['name'])

    # 2. Категории
    category_by_ext_id = {}
    for cat in data['categories']:
        if 'id' not in cat or 'name' not in cat:
            raise ImportValidationError(
                f'Категория {cat}: обязательны поля id и name.'
            )
        category, created = Category.objects.get_or_create(
            name=cat['name'],
        )
        if created:
            stats.categories_created += 1
        if not category.shops.filter(pk=shop.pk).exists():
            category.shops.add(shop)
            stats.categories_linked += 1
        category_by_ext_id[cat['id']] = category

    # 3. Товары и офферы
    seen_external_ids = set()
    for idx, item in enumerate(data['goods']):
        validate_good(item, idx)

        if item['id'] in seen_external_ids:
            raise ImportValidationError(
                f'Дублирующийся external_id {item["id"]} в goods.'
            )
        seen_external_ids.add(item['id'])

        category = category_by_ext_id.get(item['category'])
        if category is None:
            raise ImportValidationError(
                f'Товар id={item["id"]}: категория {item["category"]} '
                f'отсутствует в разделе categories.'
            )

        # 3.1. Параметры: приводим к {имя: значение}
        params = {str(k): str(v) for k, v in item['parameters'].items()}

        # 3.2. Ищем существующий Product по (name, category, точный набор params)
        product = Product.find_by_params(
            name=item['name'], category=category, params=params,
        )
        if product is None:
            product = Product.objects.create(
                name=item['name'],
                category=category,
                model=item.get('model', ''),
            )
            for pname, pvalue in params.items():
                parameter, param_created = Parameter.objects.get_or_create(name=pname)
                if param_created:
                    stats.parameters_created += 1
                ProductParameter.objects.create(
                    product=product,
                    parameter=parameter,
                    value=pvalue,
                )
            stats.products_created += 1
        else:
            stats.products_reused += 1
            # model мог обновиться у поставщика — синхронизируем
            new_model = item.get('model', '')
            if new_model and product.model != new_model:
                product.model = new_model
                product.save(update_fields=['model'])

        # 3.3. Оффер (ProductInfo) — уникален по (product, shop, external_id)
        _, info_created = ProductInfo.objects.update_or_create(
            product=product,
            shop=shop,
            external_id=item['id'],
            defaults={
                'quantity': item['quantity'],
                'price': item['price'],
                'price_rrc': item['price_rrc'],
            },
        )
        if info_created:
            stats.product_infos_created += 1
        else:
            stats.product_infos_updated += 1

    # 4. Устаревшие офферы: товары этого магазина, которых нет в новом прайсе.
    #    НЕ удаляем — на них могут ссылаться OrderItem. Ставим quantity=0.
    stale = ProductInfo.objects.filter(shop=shop).exclude(
        external_id__in=seen_external_ids,
    )
    stats.product_infos_deactivated = stale.update(quantity=0)

    logger.info('Импорт прайса завершён: %s', stats.as_dict())
    return stats


def import_from_yaml_stream(shop_user, stream) -> ImportStats:
    """Удобная обёртка: парсинг + импорт."""
    
    data = parse_yaml(stream)
    return import_products(shop_user, data)