
from unittest.mock import patch

from django.test import TestCase

from users.models import User

from users.tasks import (
    send_confirmation_email_task,
    send_password_reset_email_task,
)


class UserTasksTestCase(TestCase):

    def setUp(self):
        self.user = User.objects.create_user(
            email='user@test.ru',
            password='UserPass123!',
            type='buyer',
            is_active=True,
            username='user',
        )

    def test_confirmation_task_success(self):
        with patch(
            'users.tasks.send_confirmation_email',
            return_value=True,
        ) as sender:

            result = send_confirmation_email_task.apply(
                args=[self.user.pk, 'confirmation-token'],
                throw=True,
            )

        self.assertTrue(result.result)
        sender.assert_called_once()

    def test_password_reset_task_success(self):
        with patch(
            'users.tasks.send_password_reset_email',
            return_value=True,
        ) as sender:

            result = send_password_reset_email_task.apply(
                args=[self.user.pk, 'reset-token'],
                throw=True,
            )

        self.assertTrue(result.result)
        sender.assert_called_once()

    def test_confirmation_task_missing_user(self):
        with patch(
            'users.tasks.send_confirmation_email',
        ) as sender:

            with self.assertLogs(
                'users.tasks',
                level='WARNING',
            ):
                result = send_confirmation_email_task.apply(
                    args=[999999, 'confirmation-token'],
                    throw=True,
                )

        self.assertFalse(result.result)
        sender.assert_not_called()

    def test_password_reset_task_missing_user(self):
        with patch(
            'users.tasks.send_password_reset_email',
        ) as sender:

            with self.assertLogs(
                'users.tasks',
                level='WARNING',
            ):
                result = send_password_reset_email_task.apply(
                    args=[999999, 'reset-token'],
                    throw=True,
                )

        self.assertFalse(result.result)
        sender.assert_not_called()

    def test_confirmation_task_retries_on_email_failure(self):
        with patch(
            'users.tasks.send_confirmation_email',
            return_value=False,
        ):
            with patch.object(
                send_confirmation_email_task,
                'retry',
                side_effect=RuntimeError('retry requested'),
            ) as retry:

                with self.assertRaisesRegex(
                    RuntimeError,
                    'retry requested',
                ):
                    send_confirmation_email_task.apply(
                        args=[self.user.pk, 'confirmation-token'],
                        throw=True,
                    )

        retry.assert_called_once()

    def test_password_reset_task_retries_on_email_failure(self):
        with patch(
            'users.tasks.send_password_reset_email',
            return_value=False,
        ):
            with patch.object(
                send_password_reset_email_task,
                'retry',
                side_effect=RuntimeError('retry requested'),
            ) as retry:

                with self.assertRaisesRegex(
                    RuntimeError,
                    'retry requested',
                ):
                    send_password_reset_email_task.apply(
                        args=[self.user.pk, 'reset-token'],
                        throw=True,
                    )

        retry.assert_called_once()
