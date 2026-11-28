
from django.db import transaction
from django.db.models import F

from products.models import ProductInfo
from ..models import Order, OrderItem
from ..tasks import send_status_changed_to_buyer_task


class OrderStatusError(Exception):
    """Ошибка изменения статуса заказа."""


CANCELLABLE_STATES = {'new', 'confirmed', 'assembled'}


@transaction.atomic
def change_order_status(order_id: int, new_state: str):
    """
    Единый сервис изменения статуса заказа.

    При отмене:
    - блокирует заказ;
    - блокирует товарные предложения;
    - возвращает остатки;
    - переводит заказ в canceled.

    Повторная отмена не возвращает товары повторно.

    Возвращает (order, changed).
    """

    try:
        order = Order.objects.select_for_update().get(pk=order_id)
    except Order.DoesNotExist:
        raise OrderStatusError('Заказ не найден.')

    if order.state == 'basket':
        raise OrderStatusError('Нельзя менять статус корзины.')

    # Повторное присвоение текущего статуса ничего не меняет.
    if order.state == new_state:
        return order, False

    # Нельзя изменять уже отменённый заказ.
    if order.state == 'canceled':
        raise OrderStatusError(
            'Нельзя изменить статус уже отменённого заказа.'
        )
    
    if new_state == 'canceled':

        if order.state not in CANCELLABLE_STATES:
            raise OrderStatusError(
                'Нельзя отменить заказ на текущем этапе обработки.'
            )

        # Получаем позиции заказа
        items = list(
            OrderItem.objects.filter(order=order)
            .values('product_info_id', 'quantity')
            .order_by('product_info_id')
        )

        if not items:
            raise OrderStatusError(
                'Нельзя отменить заказ без товарных позиций.'
            )

        product_info_ids = {
            item['product_info_id'] for item in items
        }

        # Блокируем все товарные предложения в одинаковом порядке
        locked_infos = list(
            ProductInfo.objects.select_for_update()
            .filter(pk__in=product_info_ids)
            .order_by('pk')
        )

        if len(locked_infos) != len(product_info_ids):
            raise OrderStatusError(
                'Не удалось найти все товары заказа.'
            )

        # Возвращаем остатки
        quantities_by_info = {}

        for item in items:
            info_id = item['product_info_id']
            quantities_by_info[info_id] = (
                quantities_by_info.get(info_id, 0)
                + item['quantity']
            )

        for info_id, quantity in quantities_by_info.items():
            ProductInfo.objects.filter(pk=info_id).update(
                quantity=F('quantity') + quantity
            )

    order.state = new_state
    order.save(update_fields=['state'])
    
    transaction.on_commit(
        lambda: send_status_changed_to_buyer_task.delay(order.pk),
        robust=True,
    )

    return order, True
