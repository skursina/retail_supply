
from unittest.mock import patch

from django.test import TestCase
from django.core import mail

from users.models import User
from users.services.emails import (
    send_confirmation_email,
    send_password_reset_email,
)


class UserEmailTestCase(TestCase):

    def setUp(self):
        self.user = User.objects.create_user(
            email='user@test.ru',
            password='UserPass123!',
            type='buyer',
            is_active=False,
            username='user',
            first_name='Иван',
        )

    def test_confirmation_email(self):
        result = send_confirmation_email(
            self.user,
            'confirmation-token',
        )

        self.assertTrue(result)
        self.assertEqual(len(mail.outbox), 1)

        message = mail.outbox[0]

        self.assertEqual(
            message.subject,
            'Подтверждение регистрации на сервисе закупок',
        )
        self.assertEqual(message.to, ['user@test.ru'])
        self.assertIn('Иван', message.body)
        self.assertIn('confirmation-token', message.body)

    def test_confirmation_email_uses_email_if_first_name_empty(self):
        self.user.first_name = ''
        self.user.save(update_fields=['first_name'])

        result = send_confirmation_email(
            self.user,
            'confirmation-token',
        )

        self.assertTrue(result)
        self.assertIn('user@test.ru', mail.outbox[0].body)

    def test_password_reset_email(self):
        result = send_password_reset_email(
            self.user,
            'reset-token',
        )

        self.assertTrue(result)
        self.assertEqual(len(mail.outbox), 1)

        message = mail.outbox[0]

        self.assertEqual(message.subject, 'Сброс пароля')
        self.assertEqual(message.to, ['user@test.ru'])
        self.assertIn('reset-token', message.body)
        self.assertIn(
            'Если вы не запрашивали сброс',
            message.body,
        )

    def test_email_backend_returns_zero(self):
        with patch(
            'users.services.emails.send_mail',
            return_value=0,
        ):
            with self.assertLogs(
                'users.services.emails',
                level='WARNING',
            ):
                from users.services.emails import _send_email

                result = _send_email(
                    'Test subject',
                    'Test message',
                    'user@test.ru',
                )

        self.assertFalse(result)

    def test_email_backend_raises_exception(self):
        with patch(
            'users.services.emails.send_mail',
            side_effect=OSError('SMTP unavailable'),
        ):
            with self.assertLogs(
                'users.services.emails',
                level='ERROR',
            ):
                from users.services.emails import _send_email

                result = _send_email(
                    'Test subject',
                    'Test message',
                    'user@test.ru',
                )

        self.assertFalse(result)
