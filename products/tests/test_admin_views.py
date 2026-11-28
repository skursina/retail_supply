
from unittest.mock import patch, Mock

from django.test import TestCase
from django.urls import reverse
from django.contrib.auth import get_user_model
from django.contrib.messages import get_messages
from django.core.files.uploadedfile import SimpleUploadedFile

from users.models import Shop

from products.services.exceptions import (
    InvalidYamlError,
    ImportValidationError,
)

User = get_user_model()


class RunImportViewTestCase(TestCase):

    def setUp(self):
        self.password = 'TestPass123!'

        self.admin = User.objects.create_superuser(
            email='admin@test.ru',
            password=self.password,
            username='admin',
        )

        self.shop_user = User.objects.create_user(
            email='shop@test.ru',
            password=self.password,
            type='shop',
            is_active=True,
            is_staff=True,
            username='shop',
        )

        self.shop = Shop.objects.create(
            name='Test Shop',
            user=self.shop_user,
        )

        self.url = reverse('admin-run-import')

    def upload_file(self, content=b'shop: Test'):
        return SimpleUploadedFile(
            'price.yaml',
            content,
            content_type='application/x-yaml',
        )

    def get_messages(self, response):
        return [
            message.message
            for message in get_messages(response.wsgi_request)
        ]

    def test_anonymous_user_is_redirected(self):
        response = self.client.post(self.url)

        self.assertEqual(response.status_code, 302)
        self.assertIn('/admin/login/', response.url)

    def test_non_staff_user_is_forbidden(self):
        buyer = User.objects.create_user(
            email='buyer@test.ru',
            password=self.password,
            type='buyer',
            is_active=True,
            username='buyer',
        )

        self.client.force_login(buyer)

        response = self.client.post(self.url)

        self.assertEqual(response.status_code, 302)
        self.assertIn('/admin/login/', response.url)

    def test_get_request_is_not_allowed(self):
        self.client.force_login(self.admin)

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 405)

    def test_missing_file(self):
        self.client.force_login(self.admin)

        response = self.client.post(self.url)

        self.assertRedirects(
            response,
            '/admin/products/product/',
            fetch_redirect_response=False,
        )

        self.assertIn(
            'Файл не выбран.',
            self.get_messages(response),
        )

    def test_superuser_without_shop_id(self):
        self.client.force_login(self.admin)

        response = self.client.post(
            self.url,
            {'yaml_file': self.upload_file()},
        )

        self.assertEqual(response.status_code, 302)

        self.assertIn(
            'Выберите магазин для импорта.',
            self.get_messages(response),
        )

    def test_superuser_with_unknown_shop(self):
        self.client.force_login(self.admin)

        response = self.client.post(
            self.url,
            {
                'yaml_file': self.upload_file(),
                'shop_id': 999999,
            },
        )

        self.assertEqual(response.status_code, 302)

        self.assertIn(
            'Магазин не найден.',
            self.get_messages(response),
        )

    @patch('products.admin_views.import_from_yaml_stream')
    def test_successful_import(self, mocked_import):
        self.client.force_login(self.admin)

        stats = Mock()
        stats.as_dict.return_value = {
            'categories': 1,
            'products': 2,
        }

        mocked_import.return_value = stats

        response = self.client.post(
            self.url,
            {
                'yaml_file': self.upload_file(),
                'shop_id': self.shop.pk,
            },
        )

        self.assertEqual(response.status_code, 302)

        mocked_import.assert_called_once_with(
            self.shop_user,
            b'shop: Test',
        )

        self.assertTrue(
            any(
                'Импорт завершён:' in message
                for message in self.get_messages(response)
            )
        )

    @patch('products.admin_views.import_from_yaml_stream')
    def test_invalid_yaml_error(self, mocked_import):
        self.client.force_login(self.admin)

        mocked_import.side_effect = InvalidYamlError(
            'Некорректный YAML'
        )

        response = self.client.post(
            self.url,
            {
                'yaml_file': self.upload_file(),
                'shop_id': self.shop.pk,
            },
        )

        self.assertEqual(response.status_code, 302)

        self.assertIn(
            'Ошибка данных: Некорректный YAML',
            self.get_messages(response),
        )

    @patch('products.admin_views.import_from_yaml_stream')
    def test_import_validation_error(self, mocked_import):
        self.client.force_login(self.admin)

        mocked_import.side_effect = ImportValidationError(
            'Ошибка проверки данных'
        )

        response = self.client.post(
            self.url,
            {
                'yaml_file': self.upload_file(),
                'shop_id': self.shop.pk,
            },
        )

        self.assertEqual(response.status_code, 302)

        self.assertIn(
            'Ошибка данных: Ошибка проверки данных',
            self.get_messages(response),
        )

    @patch('products.admin_views.import_from_yaml_stream')
    def test_unexpected_import_error(self, mocked_import):
        self.client.force_login(self.admin)

        mocked_import.side_effect = RuntimeError(
            'Database unavailable'
        )

        response = self.client.post(
            self.url,
            {
                'yaml_file': self.upload_file(),
                'shop_id': self.shop.pk,
            },
        )

        self.assertEqual(response.status_code, 302)

        self.assertIn(
            'Импорт упал: Database unavailable',
            self.get_messages(response),
        )

    @patch('products.admin_views.import_from_yaml_stream')
    def test_shop_user_imports_into_own_shop(self, mocked_import):
        self.client.force_login(self.shop_user)

        stats = Mock()
        stats.as_dict.return_value = {'products': 1}
        mocked_import.return_value = stats

        response = self.client.post(
            self.url,
            {'yaml_file': self.upload_file()},
        )

        self.assertEqual(response.status_code, 302)

        mocked_import.assert_called_once_with(
            self.shop_user,
            b'shop: Test',
        )

    def test_shop_user_without_shop(self):
        orphan = User.objects.create_user(
            email='orphan@test.ru',
            password=self.password,
            type='shop',
            is_active=True,
            is_staff=True,
            username='orphan',
        )

        self.client.force_login(orphan)

        response = self.client.post(
            self.url,
            {'yaml_file': self.upload_file()},
        )

        self.assertEqual(response.status_code, 302)

        self.assertIn(
            'Магазин не найден.',
            self.get_messages(response),
        )
