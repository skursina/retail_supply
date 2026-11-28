
import logging

from django.db import transaction
from django.dispatch import receiver
from django_rest_passwordreset.signals import reset_password_token_created

from users.tasks import send_password_reset_email_task

logger = logging.getLogger(__name__)


@receiver(reset_password_token_created)
def on_password_reset_token_created(
    sender,
    instance,
    reset_password_token,
    **kwargs,
):
    user_id = reset_password_token.user_id
    token = reset_password_token.key

    transaction.on_commit(
        lambda: send_password_reset_email_task.delay(user_id, token),
        robust=True,
    )

    logger.info(
        'Задача отправки письма восстановления пароля '
        'поставлена в очередь для пользователя %s',
        user_id,
    )
