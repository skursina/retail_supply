
import os
import runpy
from pathlib import Path
from unittest.mock import patch

from django.test import SimpleTestCase, RequestFactory

from config.views import index


class SettingsConfigurationTestCase(SimpleTestCase):
    """Проверки различных вариантов конфигурации Django."""

    SETTINGS_PATH = (
        Path(__file__).resolve().parents[2]
        / 'config'
        / 'settings.py'
    )

    def load_settings(self, **env):
        """Повторно выполняем settings.py с заданными переменными."""

        with patch.dict(os.environ, env):
            return runpy.run_path(str(self.SETTINGS_PATH))

    def test_missing_secret_key_raises_error(self):
        """Отсутствующий SECRET_KEY вызывает RuntimeError."""

        with self.assertRaisesRegex(RuntimeError, 'SECRET_KEY'):
            self.load_settings(
                SECRET_KEY='',
                EMAIL_MODE='console',
            )

    def test_invalid_email_mode_raises_error(self):
        """Недопустимый EMAIL_MODE вызывает ValueError."""

        with self.assertRaisesRegex(ValueError, 'EMAIL_MODE'):
            self.load_settings(
                SECRET_KEY='test-secret',
                EMAIL_MODE='invalid',
            )

    def test_smtp_without_credentials_raises_error(self):
        """SMTP без обязательных параметров вызывает RuntimeError."""

        with self.assertRaisesRegex(RuntimeError, 'SMTP'):
            self.load_settings(
                SECRET_KEY='test-secret',
                EMAIL_MODE='smtp',
                EMAIL_HOST_USER='',
                EMAIL_HOST_PASSWORD='',
            )

    def test_console_email_backend_is_configured(self):
        """В консольном режиме используется ConsoleEmailBackend."""

        settings = self.load_settings(
            SECRET_KEY='test-secret',
            EMAIL_MODE='console',
        )

        self.assertEqual(
            settings['MAILERS']['default']['BACKEND'],
            'django.core.mail.backends.console.EmailBackend',
        )

    def test_smtp_email_backend_is_configured(self):
        """При наличии учётных данных используется SMTP."""

        settings = self.load_settings(
            SECRET_KEY='test-secret',
            EMAIL_MODE='smtp',
            EMAIL_HOST_USER='test@example.com',
            EMAIL_HOST_PASSWORD='test-password',
            EMAIL_HOST='smtp.example.com',
            EMAIL_PORT='465',
            EMAIL_USE_SSL='True',
        )

        mailer = settings['MAILERS']['default']

        self.assertEqual(
            mailer['BACKEND'],
            'django.core.mail.backends.smtp.EmailBackend',
        )

        self.assertEqual(
            mailer['OPTIONS']['username'],
            'test@example.com',
        )


class ConfigIndexViewTestCase(SimpleTestCase):
    """Проверки главной страницы приложения."""

    def setUp(self):
        self.factory = RequestFactory()

    @patch('config.views.render')
    def test_index_renders_index_template(self, mocked_render):
        """Главная страница отображает index.html."""

        request = self.factory.get('/')

        response = index(request)

        mocked_render.assert_called_once_with(
            request,
            'index.html',
        )

        self.assertIs(response, mocked_render.return_value)



class DjangoEntryPointsTestCase(SimpleTestCase):
    """Проверки точек входа ASGI и WSGI."""

    CONFIG_DIR = (
        Path(__file__).resolve().parents[2] / 'config'
    )

 
    def test_asgi_application_initialization(self):
        """Проверяем инициализацию ASGI-приложения."""

        import importlib
        import sys

        sys.modules.pop('config.asgi', None)

        with patch.dict(os.environ):
            os.environ.pop('DJANGO_SETTINGS_MODULE', None)

            with patch(
                'django.core.asgi.get_asgi_application'
            ) as mocked_application:

                namespace = importlib.import_module('config.asgi')

                mocked_application.assert_called_once()

                self.assertIs(
                    namespace.application,
                    mocked_application.return_value,
                )

                self.assertEqual(
                    os.environ['DJANGO_SETTINGS_MODULE'],
                    'config.settings',
                )

    def test_wsgi_application_initialization(self):
        """Проверяем инициализацию WSGI-приложения."""

        import importlib
        import sys

        sys.modules.pop('config.wsgi', None)

        with patch.dict(os.environ):
            os.environ.pop('DJANGO_SETTINGS_MODULE', None)

            with patch(
                'django.core.wsgi.get_wsgi_application'
            ) as mocked_application:

                namespace = importlib.import_module('config.wsgi')

                mocked_application.assert_called_once()

                self.assertIs(
                    namespace.application,
                    mocked_application.return_value,
                )

                self.assertEqual(
                    os.environ['DJANGO_SETTINGS_MODULE'],
                    'config.settings',
                )
