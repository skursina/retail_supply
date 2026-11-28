import logging

from django.conf import settings
from django.core.mail import send_mail

logger = logging.getLogger(__name__)


def _send_email(subject: str, message: str, recipient: str) -> bool:
    """
    Общая функция отправки email.

    True — письмо передано почтовому backend.
    False — отправка не удалась.
    """
    try:
        sent = send_mail(
            subject=subject,
            message=message,
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[recipient],
            fail_silently=False,
        )

        if sent == 1:
            logger.info('Письмо отправлено пользователю %s', recipient)
            return True

        logger.warning(
            'Почтовый backend не подтвердил отправку письма для %s',
            recipient,
        )
        return False

    except Exception:
        logger.exception(
            'Ошибка отправки письма пользователю %s',
            recipient,
        )
        return False


def send_confirmation_email(user, token: str) -> bool:
    """Отправляет письмо с токеном подтверждения регистрации."""

    subject = 'Подтверждение регистрации на сервисе закупок'

    message = (
        f'Здравствуйте, {user.first_name or user.email}!\n\n'
        'Для подтверждения регистрации передайте токен '
        'на эндпоинт POST /api/register/confirm/.\n\n'
        f'Ваш токен: {token}\n'
    )

    return _send_email(subject, message, user.email)


def send_password_reset_email(user, token: str) -> bool:
    """Отправляет письмо с токеном восстановления пароля."""

    subject = 'Сброс пароля'

    message = (
        'Здравствуйте!\n\n'
        'Вы запросили сброс пароля. Ваш токен:\n\n'
        f'{token}\n\n'
        'Если вы не запрашивали сброс — просто проигнорируйте письмо.'
    )

    return _send_email(subject, message, user.email)
