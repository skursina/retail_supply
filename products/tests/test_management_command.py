from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from django.core.management import call_command, CommandError
from django.test import TestCase

from requests.exceptions import RequestException, HTTPError

from users.models import User
from products.services.exceptions import ProductImportError


class ImportProductsCommandTestCase(TestCase):
    """Проверки команды импорта прайса."""

    def setUp(self):
        self.user = User.objects.create_user(
            email='command_shop@test.ru',
            password='Test123!',
            type='shop',
            is_active=True,
            username='command_shop',
        )

        self.email = self.user.email
        self.yaml_content = b'shop: Test Shop\ncategories: []\ngoods: []\n'

        self.stats = Mock()
        self.stats.as_dict.return_value = {
            'products_created': 1,
        }

    @patch('products.management.commands.import_products.import_from_yaml_stream')
    def test_successful_local_import(self, mock_import):
        """Успешный импорт из локального YAML-файла."""

        mock_import.return_value = self.stats

        with TemporaryDirectory() as directory:
            path = Path(directory) / 'price.yaml'
            path.write_bytes(self.yaml_content)

            output = StringIO()

            call_command(
                'import_products',
                str(path),
                email=self.email,
                stdout=output,
            )

        mock_import.assert_called_once_with(
            self.user,
            self.yaml_content,
        )

        self.assertIn('Импорт завершён', output.getvalue())

    @patch('products.management.commands.import_products.get')
    @patch('products.management.commands.import_products.import_from_yaml_stream')
    def test_successful_url_import(self, mock_import, mock_get):
        """Успешное скачивание и импорт прайса по URL."""

        mock_import.return_value = self.stats

        response = Mock()
        response.content = self.yaml_content
        mock_get.return_value = response

        output = StringIO()

        call_command(
            'import_products',
            'https://example.com/price.yaml',
            email=self.email,
            stdout=output,
        )

        mock_get.assert_called_once_with(
            'https://example.com/price.yaml',
            timeout=(5, 20),
        )

        mock_import.assert_called_once_with(
            self.user,
            self.yaml_content,
        )

        self.assertIn('Импорт завершён', output.getvalue())

    def test_supplier_not_found(self):
        """Команда отклоняет неизвестного поставщика."""

        with self.assertRaises(CommandError):
            call_command(
                'import_products',
                'price.yaml',
                email='missing@test.ru',
            )

    def test_local_file_not_found(self):
        """Команда сообщает об отсутствии локального файла."""

        with TemporaryDirectory() as directory:
            path = Path(directory) / 'missing.yaml'

            with self.assertRaises(CommandError):
                call_command(
                    'import_products',
                    str(path),
                    email=self.email,
                )

    @patch('products.management.commands.import_products.get')
    def test_download_request_exception(self, mock_get):
        """Ошибка сетевого запроса обрабатывается через CommandError."""

        mock_get.side_effect = RequestException('Ошибка соединения')

        with self.assertRaises(CommandError):
            call_command(
                'import_products',
                'https://example.com/price.yaml',
                email=self.email,
            )

    @patch('products.management.commands.import_products.get')
    def test_http_error(self, mock_get):
        """Ошибка HTTP-ответа обрабатывается через CommandError."""

        response = Mock()
        response.raise_for_status.side_effect = HTTPError('404 Not Found')
        mock_get.return_value = response

        with self.assertRaises(CommandError):
            call_command(
                'import_products',
                'https://example.com/price.yaml',
                email=self.email,
            )

    @patch('products.management.commands.import_products.import_from_yaml_stream')
    def test_import_error(self, mock_import):
        """Ошибка сервиса импорта преобразуется в CommandError."""

        mock_import.side_effect = ProductImportError(
            'Ошибка импорта прайса'
        )

        with TemporaryDirectory() as directory:
            path = Path(directory) / 'price.yaml'
            path.write_bytes(self.yaml_content)

            with self.assertRaises(CommandError):
                call_command(
                    'import_products',
                    str(path),
                    email=self.email,
                )