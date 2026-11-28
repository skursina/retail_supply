from datetime import timedelta
from unittest.mock import patch

from django.core import mail
from django_rest_passwordreset.models import ResetPasswordToken
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.authtoken.models import Token
from rest_framework.test import APITestCase

from users.models import ConfirmEmailToken, User


class RegistrationTestCase(APITestCase):
    REGISTER_URL = '/api/register/'

    def test_register_buyer_creates_inactive_user(self):
        """Тест регистрации пользователя как покупателя. Не создаст активного пользователя без подтвержденного емайла"""

        response = self.client.post(self.REGISTER_URL, {
            'email': 'new@test.ru',
            'password': 'Qwerty123!',
            'password_confirm': 'Qwerty123!',
            'first_name': 'Иван',
            'last_name': 'Иванов',
            'type': 'buyer',
        }, format='json')
        self.assertEqual(response.status_code, 201)
        user = User.objects.get(email='new@test.ru')
        self.assertFalse(user.is_active)
        self.assertEqual(user.type, 'buyer')

    def test_register_creates_confirm_token(self):
        """Создать токен для нового юзера и проверить его наличие"""

        self.client.post(self.REGISTER_URL, {
            'email': 'new2@test.ru',
            'password': 'Qwerty123!',
            'password_confirm': 'Qwerty123!',
            'first_name': 'И', 'last_name': 'И',
            'type': 'buyer',
        }, format='json')
        user = User.objects.get(email='new2@test.ru')
        self.assertTrue(ConfirmEmailToken.objects.filter(user=user).exists())

    def test_register_passwords_mismatch_returns_400(self):
        """Тест на несовпадение паролей"""

        response = self.client.post(self.REGISTER_URL, {
            'email': 'x@test.ru',
            'password': 'Qwerty123!',
            'password_confirm': 'Different',
            'first_name': 'И', 'last_name': 'И',
            'type': 'buyer',
        }, format='json')
        self.assertEqual(response.status_code, 400)

    def test_register_invalid_type_returns_400(self):
        """Недействительный тип аккаунта"""

        response = self.client.post(self.REGISTER_URL, {
            'email': 'x@test.ru',
            'password': 'Qwerty123!',
            'password_confirm': 'Qwerty123!',
            'first_name': 'И', 'last_name': 'И',
            'type': 'admin',  # недопустимо
        }, format='json')
        self.assertEqual(response.status_code, 400)

    def test_validate_rejects_invalid_user_type(self):
        """Проверяем собственную валидацию типа пользователя."""

        from rest_framework.exceptions import ValidationError
        from users.serializers import RegisterSerializer

        serializer = RegisterSerializer()

        with self.assertRaises(ValidationError):
            serializer.validate({
                'password': 'Qwerty123!',
                'password_confirm': 'Qwerty123!',
                'type': 'admin',
            })

class ConfirmEmailTestCase(APITestCase):
    CONFIRM_URL = '/api/register/confirm/'

    def setUp(self):
        self.user = User.objects.create_user(
            email='pending@test.ru', password='Qwerty123!',
            type='buyer', is_active=False, username='pending',
        )

    def test_confirm_activates_user(self):
        """Активация пользователя по ключу из почты"""

        token = ConfirmEmailToken.objects.create(user=self.user)
        response = self.client.post(self.CONFIRM_URL, {'token': token.key}, format='json')
        self.assertEqual(response.status_code, 200)
        self.user.refresh_from_db()
        self.assertTrue(self.user.is_active)
        self.assertFalse(ConfirmEmailToken.objects.filter(pk=token.pk).exists())

    def test_confirm_invalid_token_returns_400(self):
        """Проверка невалидного кода активации"""

        response = self.client.post(self.CONFIRM_URL, {'token': 'nope'}, format='json')
        self.assertEqual(response.status_code, 400)

    def test_confirm_expired_token_returns_400(self):
        """Тест с просроченным токеном"""

        token = ConfirmEmailToken.objects.create(user=self.user)
        token.created_at = timezone.now() - timedelta(days=4)
        token.save(update_fields=['created_at'])
        response = self.client.post(self.CONFIRM_URL, {'token': token.key}, format='json')
        self.assertEqual(response.status_code, 400)
        self.user.refresh_from_db()
        self.assertFalse(self.user.is_active)

    def test_confirm_already_active_user(self):
        """Повторное подтверждение уже активированного пользователя."""

        self.user.is_active = True
        self.user.save(update_fields=['is_active'])

        token = ConfirmEmailToken.objects.create(
            user=self.user,
        )

        response = self.client.post(
            self.CONFIRM_URL,
            {'token': token.key},
            format='json',
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.data['detail'],
            'Email уже подтверждён.',
        )

        self.assertFalse(
            ConfirmEmailToken.objects.filter(
                pk=token.pk,
            ).exists()
        )

class LoginTestCase(APITestCase):
    LOGIN_URL = '/api/login/'

    def test_login_active_user_returns_token(self):
        """Авторизация существующего юзера через API"""

        User.objects.create_user(
            email='a@test.ru', password='Qwerty123!',
            type='buyer', is_active=True, username='a',
        )
        response = self.client.post(self.LOGIN_URL, {
            'email': 'a@test.ru', 'password': 'Qwerty123!',
        }, format='json')
        self.assertEqual(response.status_code, 200)
        self.assertIn('token', response.data)

    def test_login_inactive_user_returns_403(self):
        """Ключевой кейс: до фикса LoginView возвращал 401."""
        User.objects.create_user(
            email='inactive@test.ru', password='Qwerty123!',
            type='buyer', is_active=False, username='inactive',
        )
        response = self.client.post(self.LOGIN_URL, {
            'email': 'inactive@test.ru', 'password': 'Qwerty123!',
        }, format='json')
        self.assertEqual(response.status_code, 403)

    def test_login_wrong_password_returns_401(self):
        """Тест на неправильный пароль"""

        User.objects.create_user(
            email='w@test.ru', password='Qwerty123!',
            type='buyer', is_active=True, username='w',
        )
        response = self.client.post(self.LOGIN_URL, {
            'email': 'w@test.ru', 'password': 'wrong',
        }, format='json')
        self.assertEqual(response.status_code, 401)

    def test_logout_deletes_token(self):
        """Тест логина и выход"""

        user = User.objects.create_user(
            email='l@test.ru', password='Qwerty123!',
            type='buyer', is_active=True, username='l',
        )
        token = Token.objects.create(user=user)
        self.client.credentials(HTTP_AUTHORIZATION=f'Token {token.key}')
        response = self.client.post('/api/logout/')
        self.assertEqual(response.status_code, 200)
        self.assertFalse(Token.objects.filter(pk=token.pk).exists())

    def test_login_nonexistent_user_returns_401(self):
        """Авторизация с несуществующим email."""

        response = self.client.post(
            self.LOGIN_URL,
            {
                'email': 'missing@test.ru',
                'password': 'Qwerty123!',
            },
            format='json',
        )

        self.assertEqual(response.status_code, 401)


@override_settings(
    MAILERS={
        'default': {
            'BACKEND': 'django.core.mail.backends.locmem.EmailBackend',
        },
    }
)
class PasswordResetTestCase(APITestCase):

    def setUp(self):
        self.user = User.objects.create_user(
            email='reset@test.ru',
            password='OldPass123!',
            type='buyer',
            is_active=True,
            username='reset',
        )

    def test_request_reset_returns_200(self):
        """Проверка запроса на восстановление пароля."""
        response = self.client.post(
            '/api/password_reset/',
            {'email': 'reset@test.ru'},
        )

        self.assertEqual(response.status_code, 200)

    def test_request_reset_sends_email(self):
        """Проверяем постановку письма восстановления пароля в Celery."""

        with patch(
            'users.services.signals.send_password_reset_email_task.delay'
        ) as mocked_task:

            with self.captureOnCommitCallbacks(execute=True):
                response = self.client.post(
                    '/api/password_reset/',
                    {'email': 'reset@test.ru'},
                )

        self.assertEqual(response.status_code, 200)

        token = ResetPasswordToken.objects.get(user=self.user)

        mocked_task.assert_called_once_with(
            self.user.pk,
            token.key,
        )

    def test_confirm_with_valid_token_changes_password(self):
        """Проверка смены пароля по действующему токену."""

        token = ResetPasswordToken.objects.create(
            user=self.user
        )

        response = self.client.post(
            '/api/password_reset/confirm/',
            {
                'token': token.key,
                'password': 'NewPass123!',
            },
            format='json',
        )

        self.assertEqual(response.status_code, 200)

        self.user.refresh_from_db()

        self.assertTrue(
            self.user.check_password('NewPass123!')
        )

        self.assertFalse(
            self.user.check_password('OldPass123!')
        )

        self.assertFalse(
            ResetPasswordToken.objects.filter(
                pk=token.pk
            ).exists()
        )


    def test_password_reset_task_sends_email(self):
        """Проверяем непосредственное выполнение Celery-задачи."""

        from users.tasks import send_password_reset_email_task

        token = ResetPasswordToken.objects.create(user=self.user)

        result = send_password_reset_email_task.apply(
            args=[self.user.pk, token.key],
            throw=True,
        )

        self.assertTrue(result.result)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ['reset@test.ru'])



from unittest.mock import patch


def test_confirmation_task_retries_on_email_failure(self):
    from users.tasks import send_confirmation_email_task

    with patch(
        'users.tasks.send_confirmation_email',
        return_value=False,
    ):
        result = send_confirmation_email_task.apply(
            args=[self.user.pk, 'TEST_TOKEN'],
            throw=False,
        )

    self.assertEqual(result.status, 'RETRY')


class ProfileTestCase(APITestCase):

    def test_profile_returns_current_user(self):
        """Профиль возвращает данные авторизованного пользователя."""

        user = User.objects.create_user(
            email='profile@test.ru',
            password='Qwerty123!',
            type='buyer',
            is_active=True,
            username='profile',
        )

        token = Token.objects.create(user=user)

        self.client.credentials(
            HTTP_AUTHORIZATION=f'Token {token.key}'
        )

        response = self.client.get('/api/profile/')

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['email'], user.email)
        self.assertEqual(response.data['username'], user.username)