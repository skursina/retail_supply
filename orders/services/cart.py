from django.db import transaction

from orders.models import Order, OrderItem
from products.models import ProductInfo
from .exceptions import CartError


def get_or_create_basket(user) -> Order:
    basket, _ = Order.objects.get_or_create(user=user, state='basket')
    return basket


@transaction.atomic
def add_to_cart(user, product_info_id: int, quantity: int = 1) -> OrderItem:
    if quantity <= 0:
        raise CartError('Количество должно быть положительным.')

    try:
        info = ProductInfo.objects.select_related('shop').get(pk=product_info_id)
    except ProductInfo.DoesNotExist:
        raise CartError('Товар не найден.')

    if not info.shop.state:
        raise CartError('Магазин временно не принимает заказы.')
    if info.quantity < quantity:
        raise CartError(f'В наличии только {info.quantity} шт.')

    basket = get_or_create_basket(user)

    item, created = OrderItem.objects.get_or_create(
        order=basket,
        product_info=info,
        defaults={'quantity': quantity},
    )
    if not created:
        new_qty = item.quantity + quantity
        if new_qty > info.quantity:
            raise CartError(f'В наличии только {info.quantity} шт.')
        item.quantity = new_qty
        item.save(update_fields=['quantity'])

    return item


@transaction.atomic
def update_cart_item(user, item_id: int, quantity: int) -> OrderItem:
    if quantity <= 0:
        raise CartError('Количество должно быть положительным.')

    try:
        item = OrderItem.objects.select_related('product_info').get(
            pk=item_id, order__user=user, order__state='basket',
        )
    except OrderItem.DoesNotExist:
        raise CartError('Позиция не найдена.')

    if quantity > item.product_info.quantity:
        raise CartError(f'В наличии только {item.product_info.quantity} шт.')

    item.quantity = quantity
    item.save(update_fields=['quantity'])
    return item


@transaction.atomic
def remove_cart_item(user, item_id: int) -> None:
    deleted, _ = OrderItem.objects.filter(
        pk=item_id, order__user=user, order__state='basket',
    ).delete()
    if not deleted:
        raise CartError('Позиция не найдена.')