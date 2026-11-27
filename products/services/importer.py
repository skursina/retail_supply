
import logging
from dataclasses import dataclass, field
from typing import Any

import yaml
from django.db import transaction

from products.models import (
    Category,
    Parameter,
    Product,
    ProductInfo,
    ProductParameter,
)
from users.models import Shop

from .exceptions import InvalidYamlError, ImportValidationError


logger = logging.getLogger(__name__)


@dataclass
class ImportStats:
    """Статистика одного импорта."""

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


REQUIRED_TOP_KEYS = ('shop', 'categories', 'goods')

REQUIRED_GOODS_KEYS = (
    'id',
    'category',
    'name',
    'price',
    'price_rrc',
    'quantity',
)


# ============================================================
# ВАЛИДАЦИЯ
# ============================================================

def _validate_non_negative_int(value, field_name):
    if type(value) is not int or value < 0:
        raise ImportValidationError(
            f'Поле {field_name} должно быть неотрицательным целым числом.'
        )


def validate_good(item: dict, idx: int) -> None:
    if not isinstance(item, dict):
        raise ImportValidationError(
            f'Товар #{idx} должен быть словарём.'
        )

    missing = [
        key for key in REQUIRED_GOODS_KEYS
        if key not in item
    ]

    if missing:
        raise ImportValidationError(
            f'Товар #{idx}: отсутствуют поля {", ".join(missing)}.'
        )

    _validate_non_negative_int(item['id'], 'id')
    _validate_non_negative_int(item['category'], 'category')

    for key in ('price', 'price_rrc', 'quantity'):
        _validate_non_negative_int(item[key], key)

    name = item['name']

    if not isinstance(name, str) or not name.strip() or len(name) > 80:
        raise ImportValidationError(
            f'Товар #{idx}: некорректное название.'
        )

    model = item.get('model', '')

    if not isinstance(model, str) or len(model) > 80:
        raise ImportValidationError(
            f'Товар #{idx}: некорректное значение model.'
        )

    parameters = item.get('parameters')

    if not isinstance(parameters, dict) or not parameters:
        raise ImportValidationError(
            f'Товар #{idx}: parameters должен быть непустым словарём.'
        )

    for key, value in parameters.items():
        if (
            not isinstance(key, str)
            or not key.strip()
            or len(key) > 40
        ):
            raise ImportValidationError(
                f'Товар #{idx}: некорректное название параметра.'
            )

        if not isinstance(value, (str, int, float, bool)):
            raise ImportValidationError(
                f'Товар #{idx}: некорректное значение параметра {key}.'
            )

        if len(str(value)) > 100:
            raise ImportValidationError(
                f'Товар #{idx}: значение параметра {key} слишком длинное.'
            )


def validate_import_data(data: dict) -> None:
    """Проверяет весь прайс до начала изменения базы."""

    if not isinstance(data, dict):
        raise ImportValidationError(
            'Корневой элемент YAML должен быть словарём.'
        )

    missing = [
        key for key in REQUIRED_TOP_KEYS
        if key not in data
    ]

    if missing:
        raise ImportValidationError(
            f'Отсутствуют обязательные поля: {", ".join(missing)}.'
        )

    shop_name = data['shop']

    if (
        not isinstance(shop_name, str)
        or not shop_name.strip()
        or len(shop_name) > 50
    ):
        raise ImportValidationError(
            'Название магазина должно содержать от 1 до 50 символов.'
        )

    categories = data['categories']
    goods = data['goods']

    if not isinstance(categories, list):
        raise ImportValidationError(
            'Поле categories должно быть списком.'
        )

    if not isinstance(goods, list):
        raise ImportValidationError(
            'Поле goods должно быть списком.'
        )

    category_ids = set()

    for idx, cat in enumerate(categories):
        if not isinstance(cat, dict):
            raise ImportValidationError(
                f'Категория #{idx} должна быть словарём.'
            )

        if 'id' not in cat or 'name' not in cat:
            raise ImportValidationError(
                f'Категория #{idx}: обязательны поля id и name.'
            )

        _validate_non_negative_int(cat['id'], 'category.id')

        if cat['id'] in category_ids:
            raise ImportValidationError(
                f'Повторяющийся ID категории {cat["id"]}.'
            )

        category_ids.add(cat['id'])

        if (
            not isinstance(cat['name'], str)
            or not cat['name'].strip()
            or len(cat['name']) > 40
        ):
            raise ImportValidationError(
                f'Категория #{idx}: некорректное название.'
            )

    external_ids = set()

    for idx, item in enumerate(goods):
        validate_good(item, idx)

        if item['id'] in external_ids:
            raise ImportValidationError(
                f'Дублирующийся external_id {item["id"]} в goods.'
            )

        external_ids.add(item['id'])

        if item['category'] not in category_ids:
            raise ImportValidationError(
                f'Товар id={item["id"]}: категория '
                f'{item["category"]} отсутствует в categories.'
            )


def parse_yaml(stream) -> dict:
    """
    Безопасно разбирает YAML.
    Не исполняет произвольные Python-объекты.
    """

    try:
        data = yaml.load(stream, Loader=yaml.SafeLoader)
    except yaml.YAMLError as exc:
        raise InvalidYamlError(
            f'Ошибка парсинга YAML: {exc}'
        ) from exc

    validate_import_data(data)

    return data


# ============================================================
# ОСНОВНОЙ ИМПОРТ
# ============================================================

@transaction.atomic
def import_products(shop_user, data: dict) -> ImportStats:
    """
    Импортирует прайс поставщика в одной транзакции.

    Порядок блокировок:
        1. Shop
        2. ProductInfo

    Пустой goods разрешён:
    все существующие предложения магазина получают quantity=0.

    Исторические цены OrderItem не изменяются.
    """

    # 1. Проверяем данные до изменения базы
    validate_import_data(data)

    if getattr(shop_user, 'type', None) != 'shop':
        raise ImportValidationError(
            'Импортировать прайс может только поставщик.'
        )

    stats = ImportStats(shop_name=data['shop'])

    # 2. Получаем или создаём магазин
    shop, _ = Shop.objects.get_or_create(
        user=shop_user,
        defaults={'name': data['shop']},
    )

    # 3. Блокируем магазин
    shop = Shop.objects.select_for_update().get(
        pk=shop.pk
    )

    # 4. Обновляем название магазина
    if shop.name != data['shop']:
        shop.name = data['shop']
        shop.save(update_fields=['name'])

    # 5. Блокируем существующие предложения магазина
    # В том же порядке, что и при оформлении заказа.
    list(
        ProductInfo.objects.select_for_update()
        .filter(shop=shop)
        .order_by('pk')
        .values_list('pk', flat=True)
    )

    # 6. Обрабатываем категории
    category_by_ext_id = {}

    for cat in data['categories']:
        category, created = Category.objects.get_or_create(
            name=cat['name'],
        )

        if created:
            stats.categories_created += 1

        if not category.shops.filter(pk=shop.pk).exists():
            category.shops.add(shop)
            stats.categories_linked += 1

        category_by_ext_id[cat['id']] = category

    # 7. Обрабатываем товары
    seen_external_ids = set()

    for item in data['goods']:
        external_id = item['id']
        seen_external_ids.add(external_id)

        category = category_by_ext_id[item['category']]

        params = {
            str(key): str(value)
            for key, value in item['parameters'].items()
        }

        # 7.1. Ищем существующий товар
        product = Product.find_by_params(
            name=item['name'],
            category=category,
            params=params,
        )

        if product is None:
            product = Product.objects.create(
                name=item['name'],
                category=category,
                model=item.get('model', ''),
            )

            for pname, pvalue in params.items():
                parameter, param_created = (
                    Parameter.objects.get_or_create(name=pname)
                )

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

            new_model = item.get('model', '')

            if new_model and product.model != new_model:
                product.model = new_model
                product.save(update_fields=['model'])

        # 7.2. Создаём или обновляем предложение
        _, info_created = ProductInfo.objects.update_or_create(
            product=product,
            shop=shop,
            external_id=external_id,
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

    # 8. Деактивируем отсутствующие предложения.
    # Не удаляем их: на них могут ссылаться оформленные заказы.
    #
    # При goods=[] этот запрос обнулит весь ассортимент магазина.
    stale = ProductInfo.objects.filter(
        shop=shop,
        quantity__gt=0,
    ).exclude(
        external_id__in=seen_external_ids,
    )

    stats.product_infos_deactivated = stale.update(
        quantity=0
    )

    logger.info(
        'Импорт прайса завершён: %s',
        stats.as_dict(),
    )

    return stats


def import_from_yaml_stream(shop_user, stream) -> ImportStats:
    """Парсинг YAML и импорт прайса."""

    data = parse_yaml(stream)

    return import_products(shop_user, data)
