
import logging

from celery import shared_task

from orders.models import Order
from orders.services.emails import (
    send_order_confirmed_to_buyer,
    send_new_order_to_admins,
    send_status_changed_to_buyer,
)

logger = logging.getLogger(__name__)


def _get_order(order_id):
    try:
        return Order.objects.select_related(
            'user',
            'contact',
        ).prefetch_related(
            'ordered_items__product_info__product',
            'ordered_items__product_info__shop',
        ).get(pk=order_id)

    except Order.DoesNotExist:
        logger.warning(
            'Заказ %s не найден для отправки уведомления.',
            order_id,
        )
        return None


@shared_task(
    bind=True,
    max_retries=3,
    default_retry_delay=60,
)
def send_order_confirmed_to_buyer_task(self, order_id):
    order = _get_order(order_id)

    if order is None:
        return False

    sent = send_order_confirmed_to_buyer(order)

    if not sent:
        raise self.retry(
            exc=RuntimeError(
                f'Не удалось отправить уведомление по заказу {order_id}.'
            )
        )

    return True


@shared_task(
    bind=True,
    max_retries=3,
    default_retry_delay=60,
)
def send_new_order_to_admins_task(self, order_id):
    order = _get_order(order_id)

    if order is None:
        return False

    sent = send_new_order_to_admins(order)

    if not sent:
        raise self.retry(
            exc=RuntimeError(
                f'Не удалось уведомить администраторов о заказе {order_id}.'
            )
        )

    return True


@shared_task(
    bind=True,
    max_retries=3,
    default_retry_delay=60,
)
def send_status_changed_to_buyer_task(self, order_id):
    order = _get_order(order_id)

    if order is None:
        return False

    sent = send_status_changed_to_buyer(order)

    if not sent:
        raise self.retry(
            exc=RuntimeError(
                f'Не удалось отправить изменение статуса заказа {order_id}.'
            )
        )

    return True
