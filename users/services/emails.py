
import logging

from django.conf import settings
from django.core.mail import send_mail

logger = logging.getLogger(__name__)


def send_confirmation_email(user, token: str) -> bool:
    """
    Отправляет письмо с токеном подтверждения регистрации.

    Возвращает:
        True — письмо передано почтовому backend.
        False — произошла ошибка отправки.
    """
    subject = 'Подтверждение регистрации на сервисе закупок'

    message = (
        f'Здравствуйте, {user.first_name or user.email}!\n\n'
        f'Для подтверждения регистрации передайте токен\n'
        f'на эндпоинт POST /api/register/confirm/.\n\n'
        f'Ваш токен: {token}\n'
    )

    try:
        sent = send_mail(
            subject=subject,
            message=message,
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[user.email],
            fail_silently=False,
        )

        if sent == 1:
            logger.info(
                'Письмо подтверждения отправлено пользователю %s',
                user.email,
            )
            return True

        logger.warning(
            'Почтовый backend не подтвердил отправку письма для %s',
            user.email,
        )
        return False

    except Exception:
        logger.exception(
            'Ошибка отправки confirmation email для %s',
            user.email,
        )
        return False


def send_password_reset_email(user, token: str) -> bool:
    """
    Отправляет письмо с токеном восстановления пароля.

    Возвращает:
        True — письмо передано почтовому backend.
        False — произошла ошибка отправки.
    """
    subject = 'Сброс пароля'

    message = (
        f'Здравствуйте!\n\n'
        f'Вы запросили сброс пароля. Ваш токен:\n\n'
        f'{token}\n\n'
        f'Если вы не запрашивали сброс — просто проигнорируйте письмо.'
    )

    try:
        sent = send_mail(
            subject=subject,
            message=message,
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[user.email],
            fail_silently=False,
        )

        if sent == 1:
            logger.info(
                'Письмо восстановления пароля отправлено пользователю %s',
                user.email,
            )
            return True

        logger.warning(
            'Почтовый backend не подтвердил отправку письма восстановления для %s',
            user.email,
        )
        return False

    except Exception:
        logger.exception(
            'Ошибка отправки password reset email для %s',
            user.email,
        )
        return False
