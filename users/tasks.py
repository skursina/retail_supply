
import logging

from celery import shared_task
from django.contrib.auth import get_user_model

from users.services.emails import (
    send_confirmation_email,
    send_password_reset_email,
)

logger = logging.getLogger(__name__)

User = get_user_model()


@shared_task(
    bind=True,
    max_retries=3,
    default_retry_delay=60,
)
def send_confirmation_email_task(self, user_id, token):
    try:
        user = User.objects.get(pk=user_id)
    except User.DoesNotExist:
        logger.warning(
            'Пользователь %s не найден для отправки подтверждения.',
            user_id,
        )
        return False

    sent = send_confirmation_email(user, token)

    if not sent:
        raise self.retry(
            exc=RuntimeError(
                f'Не удалось отправить письмо регистрации: {user_id}'
            )
        )

    return True


@shared_task(
    bind=True,
    max_retries=3,
    default_retry_delay=60,
)
def send_password_reset_email_task(self, user_id, token):
    try:
        user = User.objects.get(pk=user_id)
    except User.DoesNotExist:
        logger.warning(
            'Пользователь %s не найден для восстановления пароля.',
            user_id,
        )
        return False

    sent = send_password_reset_email(user, token)

    if not sent:
        raise self.retry(
            exc=RuntimeError(
                f'Не удалось отправить письмо восстановления пароля: {user_id}'
            )
        )

    return True
