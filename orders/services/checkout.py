
from django.db import transaction

from users.models import Contact, Shop
from products.models import ProductInfo

from .exceptions import CheckoutError
from ..models import Order


@transaction.atomic
def confirm_order(user, contact_id: int) -> Order:
    """
    Подтверждает заказ и резервирует товары.

    Порядок блокировок:
      1. Order (корзина)
      2. Shop
      3. ProductInfo

    Цена фиксируется на момент подтверждения.
    Все изменения выполняются в одной транзакции.
    """

    # 1. Блокируем корзину
    try:
        basket = Order.objects.select_for_update().get(
            user=user,
            state='basket',
        )
    except Order.DoesNotExist:
        raise CheckoutError('Корзина пуста.')

    # 2. Получаем позиции корзины
    items = list(
        basket.ordered_items.select_related(
            'product_info__product',
        ).order_by('product_info_id')
    )

    if not items:
        raise CheckoutError('Корзина пуста.')

    # 3. Проверяем контакт
    try:
        contact = Contact.objects.get(
            pk=contact_id,
            user=user,
        )
    except Contact.DoesNotExist:
        raise CheckoutError('Контакт не найден.')

    if contact.type != 'address':
        raise CheckoutError(
            'Для доставки нужен адрес, а не телефон.'
        )

    product_info_ids = {
        item.product_info_id for item in items
    }

    # 4. Получаем идентификаторы магазинов.
    # На этом этапе только читаем данные, не блокируя ProductInfo.
    shop_ids = set(
        ProductInfo.objects.filter(
            pk__in=product_info_ids,
        ).values_list('shop_id', flat=True)
    )

    if not shop_ids:
        raise CheckoutError('Товары заказа недоступны.')

    # 5. Сначала блокируем магазины
    locked_shops = list(
        Shop.objects.select_for_update()
        .filter(pk__in=shop_ids)
        .order_by('pk')
    )

    shops_by_id = {
        shop.pk: shop for shop in locked_shops
    }

    if len(shops_by_id) != len(shop_ids):
        raise CheckoutError(
            'Один из магазинов больше недоступен.'
        )

    # 6. Затем блокируем товарные предложения
    locked_infos = list(
        ProductInfo.objects.select_for_update()
        .filter(pk__in=product_info_ids)
        .select_related('product')
        .order_by('pk')
    )

    info_by_id = {
        info.pk: info for info in locked_infos
    }

    if len(info_by_id) != len(product_info_ids):
        raise CheckoutError(
            'Один из товаров больше недоступен.'
        )

    # Проверяем, что принадлежность товаров магазинам
    # не изменилась между чтением и блокировкой.
    actual_shop_ids = {
        info.shop_id for info in locked_infos
    }

    if actual_shop_ids != shop_ids:
        raise CheckoutError(
            'Изменились данные магазинов. Повторите оформление.'
        )

    # 7. Проверяем все позиции до изменения данных
    errors = []

    for item in items:
        info = info_by_id[item.product_info_id]
        shop = shops_by_id[info.shop_id]

        if not shop.state:
            errors.append(
                f'{info.product.name}: '
                f'магазин «{shop.name}» закрыт.'
            )
            continue

        if info.quantity < item.quantity:
            errors.append(
                f'{info.product.name}: '
                f'в наличии {info.quantity}, '
                f'в заказе {item.quantity}.'
            )

    if errors:
        raise CheckoutError('; '.join(errors))

    # 8. Фиксируем цены и резервируем товары
    for item in items:
        info = info_by_id[item.product_info_id]

        item.price_at_purchase = info.price
        item.save(update_fields=['price_at_purchase'])

        info.quantity -= item.quantity
        info.save(update_fields=['quantity'])

    # 9. Подтверждаем заказ
    basket.state = 'new'
    basket.contact = contact

    basket.save(
        update_fields=['state', 'contact']
    )

    return basket
