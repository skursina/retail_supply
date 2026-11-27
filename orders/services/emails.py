import logging
from django.conf import settings
from django.core.mail import send_mail

from users.models import User

logger = logging.getLogger(__name__)


def _format_items(order) -> str:
    lines = []
    for item in order.ordered_items.all():
        info = item.product_info
        lines.append(
            f'- {info.product.name} | {info.shop.name} | '
            f'{info.price} × {item.quantity} = {info.price * item.quantity}'
        )
    return '\n'.join(lines)


def send_order_confirmed_to_buyer(order) -> None:
    subject = f'Заказ №{order.id} подтверждён'
    message = (
        f'Здравствуйте!\n\n'
        f'Ваш заказ №{order.id} принят.\n\n'
        f'Позиции:\n{_format_items(order)}\n\n'
        f'Адрес доставки: {order.contact}\n'
    )
    try:
        send_mail(subject, message, settings.DEFAULT_FROM_EMAIL, [order.user.email])
    except Exception:
        logger.exception('Не удалось отправить письмо покупателю по заказу %s', order.id)


def send_new_order_to_admins(order) -> None:
    subject = f'Новый заказ №{order.id}'
    message = (
        f'Поступил новый заказ от {order.user.email}.\n\n'
        f'Позиции:\n{_format_items(order)}\n\n'
        f'Адрес: {order.contact}\n'
    )
    recipients = list(User.objects.filter(is_staff=True).values_list('email', flat=True))

    if not recipients:
        logger.warning('Нет админов для уведомления о заказе %s', order.id)
        return
    try:
        send_mail(subject, message, settings.DEFAULT_FROM_EMAIL, recipients)
    except Exception:
        logger.exception('Не удалось отправить письмо админам по заказу %s', order.id)


def send_status_changed_to_buyer(order) -> None:
    """Уведомление покупателя о смене статуса заказа."""

    subject = f'Статус заказа №{order.id} изменён: {order.get_state_display()}'
    message = (
        f'Новый статус заказа №{order.id}: {order.get_state_display()}.\n\n'
        f'Позиции:\n{_format_items(order)}'
    )
    try:
        send_mail(subject, message, settings.DEFAULT_FROM_EMAIL, [order.user.email])
    except Exception:
        logger.exception(
            'Не удалось отправить письмо о смене статуса заказа %s', order.id,
        )