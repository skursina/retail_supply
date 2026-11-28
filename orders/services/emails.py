
import logging

from django.conf import settings
from django.core.mail import send_mail

from users.models import User

logger = logging.getLogger(__name__)


def _format_items(order) -> str:
    lines = []

    for item in order.ordered_items.all():
        info = item.product_info

        # Используем историческую цену
        price = (
            item.price_at_purchase
            if item.price_at_purchase is not None
            else info.price
        )

        lines.append(
            f'- {info.product.name} | {info.shop.name} | '
            f'{price} × {item.quantity} = {price * item.quantity}'
        )

    return '\n'.join(lines)


def send_order_confirmed_to_buyer(order) -> bool:
    subject = f'Заказ №{order.id} подтверждён'

    message = (
        f'Здравствуйте!\n\n'
        f'Ваш заказ №{order.id} принят.\n\n'
        f'Позиции:\n{_format_items(order)}\n\n'
        f'Адрес доставки: {order.contact}\n'
    )

    try:
        sent = send_mail(
            subject,
            message,
            settings.DEFAULT_FROM_EMAIL,
            [order.user.email],
            fail_silently=False,
        )

        return sent == 1

    except Exception:
        logger.exception(
            'Не удалось отправить письмо покупателю по заказу %s',
            order.id,
        )
        return False


def send_new_order_to_admins(order) -> bool:
    subject = f'Новый заказ №{order.id}'

    message = (
        f'Поступил новый заказ от {order.user.email}.\n\n'
        f'Позиции:\n{_format_items(order)}\n\n'
        f'Адрес: {order.contact}\n'
    )

    recipients = list(
        User.objects.filter(
            is_staff=True,
            is_superuser=True,
            is_active=True,
        ).values_list('email', flat=True)
    )

    if not recipients:
        logger.warning(
            'Нет администраторов для уведомления о заказе %s',
            order.id,
        )
        return True

    try:
        sent = send_mail(
            subject,
            message,
            settings.DEFAULT_FROM_EMAIL,
            recipients,
            fail_silently=False,
        )

        return sent == 1

    except Exception:
        logger.exception(
            'Не удалось отправить письмо администраторам по заказу %s',
            order.id,
        )
        return False


def send_status_changed_to_buyer(order) -> bool:
    subject = (
        f'Статус заказа №{order.id} изменён: '
        f'{order.get_state_display()}'
    )

    message = (
        f'Новый статус заказа №{order.id}: '
        f'{order.get_state_display()}.\n\n'
        f'Позиции:\n{_format_items(order)}'
    )

    try:
        sent = send_mail(
            subject,
            message,
            settings.DEFAULT_FROM_EMAIL,
            [order.user.email],
            fail_silently=False,
        )

        return sent == 1

    except Exception:
        logger.exception(
            'Не удалось отправить письмо о смене статуса заказа %s',
            order.id,
        )
        return False
