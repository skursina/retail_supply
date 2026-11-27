
import logging

from django.dispatch import receiver
from django_rest_passwordreset.signals import reset_password_token_created

from .emails import send_password_reset_email

logger = logging.getLogger(__name__)


@receiver(reset_password_token_created)
def on_password_reset_token_created(
    sender,
    instance,
    reset_password_token,
    **kwargs,
):
    """
    Отправляет письмо с токеном восстановления пароля.
    Фиксирует результат отправки в журнале.
    """
    user = reset_password_token.user

    email_sent = send_password_reset_email(
        user,
        reset_password_token.key,
    )

    if not email_sent:
        logger.error(
            'Не удалось отправить письмо восстановления пароля пользователю %s',
            user.email,
        )
        return

    logger.info(
        'Письмо восстановления пароля отправлено пользователю %s',
        user.email,
    )
