import socket
from unittest.mock import patch, Mock

from rest_framework.authtoken.models import Token
from rest_framework.test import APITestCase

from users.models import User, Shop
from products.models import Category, Parameter, Product, ProductInfo, ProductParameter


class CatalogTestCase(APITestCase):

    def setUp(self):
        self.shop_user = User.objects.create_user(
            email='s@t.ru', password='x', type='shop',
            is_active=True, username='s',
        )
        self.shop = Shop.objects.create(name='S1', user=self.shop_user)
        self.cat = Category.objects.create(name='Смартфоны')
        self.cat.shops.add(self.shop)

        self.p1 = Product.objects.create(name='iPhone', category=self.cat)
        self.p2 = Product.objects.create(name='Samsung', category=self.cat)
        color = Parameter.objects.create(name='Цвет')
        ProductParameter.objects.create(product=self.p1, parameter=color, value='Black')

        self.info1 = ProductInfo.objects.create(
            product=self.p1, shop=self.shop, external_id=1,
            quantity=10, price=100000, price_rrc=110000,
        )
        self.info2 = ProductInfo.objects.create(
            product=self.p2, shop=self.shop, external_id=2,
            quantity=5, price=50000, price_rrc=60000,
        )

    def test_catalog_publicly_available(self):
        """Тестируем публичную доступность каталога"""

        response = self.client.get('/api/products/')
        self.assertEqual(response.status_code, 200)

    def test_catalog_search(self):
        """Поиск по названию товара в API-каталоге"""

        response = self.client.get('/api/products/?search=iphone')
        self.assertEqual(response.status_code, 200)
        names = [p['name'] for p in response.data['results']]
        self.assertEqual(names, ['iPhone'])

    def test_catalog_filter_by_price(self):
        """Фильтр товаров по ценовому диапазону"""
        response = self.client.get('/api/products/?min_price=60000')
        names = [p['name'] for p in response.data['results']]
        self.assertEqual(names, ['iPhone'])

    def test_product_detail_contains_offers(self):
        """Детали продукта содержать список предложений магазинов"""

        response = self.client.get(f'/api/products/{self.p1.id}/')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data['infos']), 1)
        self.assertEqual(response.data['infos'][0]['price'], 100000)

    def test_filter_by_parameter(self):
        response = self.client.get('/api/products/', {'param_цвет': 'Black'})
        self.assertEqual(response.status_code, 200)
        names = [p['name'] for p in response.data['results']]
        self.assertEqual(names, ['iPhone'])

    def test_filter_by_parameter_case_insensitive(self):
        response = self.client.get('/api/products/', {'param_ЦВЕТ': 'BLACK'})
        self.assertEqual(response.status_code, 200)
        names = [p['name'] for p in response.data['results']]
        self.assertEqual(names, ['iPhone'])

    def test_filter_by_unknown_parameter_returns_empty(self):
        response = self.client.get('/api/products/', {'param_цвет': 'Красный'})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['results'], [])

    def test_filter_by_multiple_parameters_and_logic(self):
        """AND: товар должен иметь ОБА параметра."""
        # У self.p1 есть только Цвет=Black, Памяти нет
        response = self.client.get('/api/products/', {
            'param_цвет': 'Black',
            'param_память': '512GB',
        })
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['results'], [])

    
    def test_catalog_filter_by_category(self):
        """Фильтрация каталога по категории."""
        response = self.client.get(
            '/api/products/',
            {'category': self.cat.id},
        )

        self.assertEqual(response.status_code, 200)
        names = [p['name'] for p in response.data['results']]
        self.assertEqual(set(names), {'iPhone', 'Samsung'})

    def test_catalog_filter_by_shop(self):
        """Фильтрация каталога по магазину."""
        response = self.client.get(
            '/api/products/',
            {'shop': self.shop.id},
        )

        self.assertEqual(response.status_code, 200)
        names = [p['name'] for p in response.data['results']]
        self.assertEqual(set(names), {'iPhone', 'Samsung'})

    def test_catalog_filter_by_max_price(self):
        """Фильтрация по максимальной цене."""
        response = self.client.get(
            '/api/products/',
            {'max_price': 60000},
        )

        self.assertEqual(response.status_code, 200)
        names = [p['name'] for p in response.data['results']]
        self.assertEqual(names, ['Samsung'])

    def test_catalog_empty_parameter_is_ignored(self):
        """Пустой параметр фильтра пропускается."""
        response = self.client.get(
            '/api/products/',
            {'param_': 'Black'},
        )

        self.assertEqual(response.status_code, 200)
        names = [p['name'] for p in response.data['results']]
        self.assertEqual(set(names), {'iPhone', 'Samsung'})

    def test_parameters_list_is_public_and_sorted(self):
        """Список характеристик доступен без авторизации и отсортирован."""

        Parameter.objects.create(name='Аккумулятор')
        Parameter.objects.create(name='Память')

        response = self.client.get('/api/products/parameters/')

        self.assertEqual(response.status_code, 200)

        names = [item['name'] for item in response.data]

        self.assertEqual(
            names,
            sorted(names),
        )


class PartnerUpdatePermissionTestCase(APITestCase):

    def setUp(self):
        self.buyer = User.objects.create_user(
            email='b@t.ru', password='x', type='buyer',
            is_active=True, username='b',
        )
        self.shop_user = User.objects.create_user(
            email='s@t.ru', password='x', type='shop',
            is_active=True, username='s',
        )

    def test_anonymous_forbidden(self):
        """Анонимные пользователи заблокирован"""

        response = self.client.post('/api/partner/update/', {'url': 'http://x'})
        self.assertIn(response.status_code, (401, 403))

    def test_buyer_forbidden(self):
        """Покупатели тоже блокируются"""

        token = Token.objects.create(user=self.buyer)
        self.client.credentials(HTTP_AUTHORIZATION=f'Token {token.key}')
        response = self.client.post('/api/partner/update/', {'url': 'http://x'})
        self.assertEqual(response.status_code, 403)

    def test_shop_without_url_returns_400(self):
        """Для магазинов должен быть указан url"""

        token = Token.objects.create(user=self.shop_user)
        self.client.credentials(HTTP_AUTHORIZATION=f'Token {token.key}')
        response = self.client.post('/api/partner/update/', {})
        self.assertEqual(response.status_code, 400)

    def test_shop_with_invalid_url_returns_400(self):
        """Некорректно заданный URL"""
        token = Token.objects.create(user=self.shop_user)
        self.client.credentials(HTTP_AUTHORIZATION=f'Token {token.key}')
        response = self.client.post('/api/partner/update/', {'url': 'not-a-url'})
        self.assertEqual(response.status_code, 400)

from django.core.files.uploadedfile import SimpleUploadedFile

YAML_OK = b"""
shop: "Test Shop"
categories:
  - id: 1
    name: "Cat A"
goods:
  - id: 1
    category: 1
    name: "Phone"
    model: "P1"
    price: 100
    price_rrc: 120
    quantity: 5
    parameters:
      Color: "Black"
"""


class PartnerUploadTestCase(APITestCase):

    def setUp(self):
        self.shop_user = User.objects.create_user(
            email='up@t.ru', password='x', type='shop',
            is_active=True, username='up',
        )
        token, _ = Token.objects.get_or_create(user=self.shop_user)
        self.client.credentials(HTTP_AUTHORIZATION=f'Token {token.key}')

    def _upload(self, content, name='price.yaml'):
        f = SimpleUploadedFile(name, content, content_type='application/x-yaml')
        return self.client.post('/api/partner/upload/', {'file': f}, format='multipart')

    def test_valid_yaml_uploads(self):
        response = self._upload(YAML_OK)
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data['Status'])
        self.assertEqual(ProductInfo.objects.count(), 1)

    def test_non_yaml_extension_rejected(self):
        response = self._upload(b'anything', name='price.txt')
        self.assertEqual(response.status_code, 400)

    def test_buyer_cannot_upload(self):
        buyer = User.objects.create_user(
            email='b@t.ru', password='x', type='buyer',
            is_active=True, username='b',
        )
        token, _ = Token.objects.get_or_create(user=buyer)
        self.client.credentials(HTTP_AUTHORIZATION=f'Token {token.key}')
        response = self._upload(YAML_OK)
        self.assertEqual(response.status_code, 403)

    def test_invalid_yaml_rejected(self):
        response = self._upload(b'shop: [not closed')
        self.assertEqual(response.status_code, 400)



class PartnerUpdateSecurityTestCase(APITestCase):

    def setUp(self):
        self.shop_user = User.objects.create_user(
            email='security@test.ru',
            password='Qwerty123!',
            type='shop',
            is_active=True,
            username='security',
        )

        token = Token.objects.create(user=self.shop_user)

        self.client.credentials(
            HTTP_AUTHORIZATION=f'Token {token.key}'
        )

    @patch('products.views.get')
    @patch('products.views.socket.getaddrinfo')
    def test_valid_https_url_imports_yaml(self, mock_dns, mock_get):
        """Публичный HTTPS-адрес позволяет загрузить прайс."""

        mock_dns.return_value = [
            (
                socket.AF_INET,
                socket.SOCK_STREAM,
                6,
                '',
                ('93.184.216.34', 443),
            )
        ]

        response_mock = Mock()
        response_mock.status_code = 200
        response_mock.headers = {
            'Content-Length': str(len(YAML_OK))
        }
        response_mock.iter_content.return_value = [YAML_OK]
        response_mock.is_redirect = False

        mock_get.return_value = response_mock

        response = self.client.post(
            '/api/partner/update/',
            {'url': 'https://supplier.example/price.yaml'},
            format='json',
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(ProductInfo.objects.count(), 1)

        mock_get.assert_called_once()

    @patch('products.views.get')
    @patch('products.views.socket.getaddrinfo')
    def test_private_ip_is_rejected(self, mock_dns, mock_get):
        """Запрещается обращение к приватному IP."""

        mock_dns.return_value = [
            (
                socket.AF_INET,
                socket.SOCK_STREAM,
                6,
                '',
                ('192.168.1.10', 443),
            )
        ]

        response = self.client.post(
            '/api/partner/update/',
            {'url': 'https://internal.example/price.yaml'},
            format='json',
        )

        self.assertEqual(response.status_code, 400)
        mock_get.assert_not_called()

    @patch('products.views.get')
    def test_http_url_is_rejected(self, mock_get):
        """Разрешён только HTTPS."""

        response = self.client.post(
            '/api/partner/update/',
            {'url': 'http://supplier.example/price.yaml'},
            format='json',
        )

        self.assertEqual(response.status_code, 400)
        mock_get.assert_not_called()

    def test_empty_url_returns_400(self):
        response = self.client.post(
            '/api/partner/update/',
            {},
            format='json',
        )

        self.assertEqual(response.status_code, 400)

    @patch('products.views.get')
    @patch('products.views.socket.getaddrinfo')
    def test_redirect_is_rejected(self, mock_dns, mock_get):
        """Перенаправление на другой адрес запрещено."""

        mock_dns.return_value = [
            (
                socket.AF_INET,
                socket.SOCK_STREAM,
                6,
                '',
                ('93.184.216.34', 443),
            )
        ]

        response_mock = Mock()
        response_mock.status_code = 302
        response_mock.headers = {'Location': 'http://127.0.0.1'}
        response_mock.iter_content.return_value = []

        mock_get.return_value = response_mock

        response = self.client.post(
            '/api/partner/update/',
            {'url': 'https://supplier.example/price.yaml'},
            format='json',
        )

        self.assertEqual(response.status_code, 400)
        mock_get.assert_called_once()


    @patch('products.views.socket.getaddrinfo')
    @patch('products.views.get')
    def test_url_with_credentials_is_rejected(self, mock_get, mock_dns):
        response = self.client.post(
            '/api/partner/update/',
            {'url': 'https://user:password@supplier.example/price.yaml'},
            format='json',
        )

        self.assertEqual(response.status_code, 400)
        mock_dns.assert_not_called()
        mock_get.assert_not_called()

    @patch('products.views.socket.getaddrinfo')
    @patch('products.views.get')
    def test_non_standard_port_is_rejected(self, mock_get, mock_dns):
        response = self.client.post(
            '/api/partner/update/',
            {'url': 'https://supplier.example:8443/price.yaml'},
            format='json',
        )

        self.assertEqual(response.status_code, 400)
        mock_dns.assert_not_called()
        mock_get.assert_not_called()

    @patch('products.views.socket.getaddrinfo')
    def test_invalid_port_is_rejected(self, mock_dns):
        response = self.client.post(
            '/api/partner/update/',
            {'url': 'https://supplier.example:abc/price.yaml'},
            format='json',
        )

        self.assertEqual(response.status_code, 400)
        mock_dns.assert_not_called()

    @patch('products.views.socket.getaddrinfo')
    def test_missing_hostname_is_rejected(self, mock_dns):
        response = self.client.post(
            '/api/partner/update/',
            {'url': 'https:///price.yaml'},
            format='json',
        )

        self.assertEqual(response.status_code, 400)
        mock_dns.assert_not_called()

    @patch(
        'products.views.socket.getaddrinfo',
        side_effect=socket.gaierror('DNS error'),
    )
    def test_dns_error_is_handled(self, mock_dns):
        response = self.client.post(
            '/api/partner/update/',
            {'url': 'https://supplier.example/price.yaml'},
            format='json',
        )

        self.assertEqual(response.status_code, 400)

    @patch(
        'products.views.socket.getaddrinfo',
        return_value=[],
    )
    def test_empty_dns_result_is_rejected(self, mock_dns):
        response = self.client.post(
            '/api/partner/update/',
            {'url': 'https://supplier.example/price.yaml'},
            format='json',
        )

        self.assertEqual(response.status_code, 400)



class DownloadYamlTestCase(APITestCase):

    @patch('products.views.validate_import_url')
    @patch('products.views.get')
    def test_content_length_too_large(self, mock_get, mock_validate):
        from products.views import download_yaml_from_url, MAX_YAML_SIZE

        response_mock = Mock()
        response_mock.status_code = 200
        response_mock.headers = {
            'Content-Length': str(MAX_YAML_SIZE + 1),
        }
        mock_get.return_value = response_mock

        with self.assertRaisesRegex(ValueError, '5 МБ'):
            download_yaml_from_url('https://supplier.example/price.yaml')

        response_mock.close.assert_called_once()

    @patch('products.views.validate_import_url')
    @patch('products.views.get')
    def test_invalid_content_length(self, mock_get, mock_validate):
        from products.views import download_yaml_from_url

        response_mock = Mock()
        response_mock.status_code = 200
        response_mock.headers = {
            'Content-Length': 'invalid',
        }
        mock_get.return_value = response_mock

        with self.assertRaisesRegex(ValueError, 'Content-Length'):
            download_yaml_from_url('https://supplier.example/price.yaml')

        response_mock.close.assert_called_once()

    @patch('products.views.validate_import_url')
    @patch('products.views.get')
    def test_stream_too_large(self, mock_get, mock_validate):
        from products.views import download_yaml_from_url, MAX_YAML_SIZE

        response_mock = Mock()
        response_mock.status_code = 200
        response_mock.headers = {}
        response_mock.iter_content.return_value = [
            b'x' * (MAX_YAML_SIZE + 1),
        ]
        mock_get.return_value = response_mock

        with self.assertRaisesRegex(ValueError, '5 МБ'):
            download_yaml_from_url('https://supplier.example/price.yaml')

        response_mock.close.assert_called_once()

    @patch('products.views.validate_import_url')
    @patch('products.views.get')
    def test_empty_file_rejected(self, mock_get, mock_validate):
        from products.views import download_yaml_from_url

        response_mock = Mock()
        response_mock.status_code = 200
        response_mock.headers = {}
        response_mock.iter_content.return_value = [b'', b'']
        mock_get.return_value = response_mock

        with self.assertRaisesRegex(ValueError, 'пустой файл'):
            download_yaml_from_url('https://supplier.example/price.yaml')

        response_mock.close.assert_called_once()

    @patch('products.views.validate_import_url')
    @patch('products.views.get')
    def test_empty_chunks_are_skipped(self, mock_get, mock_validate):
        from products.views import download_yaml_from_url

        response_mock = Mock()
        response_mock.status_code = 200
        response_mock.headers = {}
        response_mock.iter_content.return_value = [
            b'',
            b'shop: Test',
            b'',
            b'\ngoods: []',
        ]
        mock_get.return_value = response_mock

        result = download_yaml_from_url(
            'https://supplier.example/price.yaml'
        )

        self.assertEqual(result, b'shop: Test\ngoods: []')
        response_mock.close.assert_called_once()



class ValidateImportUrlTestCase(APITestCase):

    @patch('products.views.socket.getaddrinfo')
    def test_valid_https_url(self, mock_dns):
        from products.views import validate_import_url

        mock_dns.return_value = [
            (socket.AF_INET, socket.SOCK_STREAM, 6, '',
             ('8.8.8.8', 443))
        ]

        result = validate_import_url('https://example.com/price.yaml')

        self.assertIsNone(result)

    def test_non_string_url(self):
        from products.views import validate_import_url

        with self.assertRaisesRegex(ValueError, 'строкой'):
            validate_import_url(None)

    def test_malformed_url(self):
        from products.views import validate_import_url

        with self.assertRaises(ValueError):
            validate_import_url('https://[invalid')

    def test_http_url_rejected(self):
        from products.views import validate_import_url

        with self.assertRaisesRegex(ValueError, 'HTTPS'):
            validate_import_url('http://example.com/price.yaml')

    def test_missing_hostname(self):
        from products.views import validate_import_url

        with self.assertRaisesRegex(ValueError, 'адрес сервера'):
            validate_import_url('https:///price.yaml')

    def test_credentials_rejected(self):
        from products.views import validate_import_url

        with self.assertRaisesRegex(ValueError, 'учётными данными'):
            validate_import_url(
                'https://user:password@example.com/price.yaml'
            )

    def test_invalid_port(self):
        from products.views import validate_import_url

        with self.assertRaisesRegex(ValueError, 'порт'):
            validate_import_url('https://example.com:abc/price.yaml')

    def test_non_standard_port_rejected(self):
        from products.views import validate_import_url

        with self.assertRaisesRegex(ValueError, '443'):
            validate_import_url('https://example.com:8443/price.yaml')

    @patch('products.views.socket.getaddrinfo')
    def test_dns_error(self, mock_dns):
        from products.views import validate_import_url

        mock_dns.side_effect = socket.gaierror()

        with self.assertRaisesRegex(ValueError, 'IP-адрес'):
            validate_import_url('https://example.com/price.yaml')

    @patch('products.views.socket.getaddrinfo')
    def test_empty_dns_result(self, mock_dns):
        from products.views import validate_import_url

        mock_dns.return_value = []

        with self.assertRaisesRegex(ValueError, 'IP-адресов'):
            validate_import_url('https://example.com/price.yaml')

    @patch('products.views.socket.getaddrinfo')
    def test_private_ip_rejected(self, mock_dns):
        from products.views import validate_import_url

        mock_dns.return_value = [
            (socket.AF_INET, socket.SOCK_STREAM, 6, '',
             ('127.0.0.1', 443))
        ]

        with self.assertRaisesRegex(ValueError, 'локальным'):
            validate_import_url('https://example.com/price.yaml')



class PartnerUpdateErrorTestCase(APITestCase):

    def setUp(self):
        self.user = User.objects.create_user(
            email='partner_error@test.ru',
            password='TestPass123!',
            type='shop',
            is_active=True,
            username='partner_error',
        )
        token = Token.objects.create(user=self.user)
        self.client.credentials(
            HTTP_AUTHORIZATION=f'Token {token.key}'
        )

    @patch('products.views.download_yaml_from_url')
    def test_download_value_error(self, mocked_download):
        mocked_download.side_effect = ValueError('Некорректный URL.')

        response = self.client.post(
            '/api/partner/update/',
            {'url': 'https://example.com/price.yaml'},
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data['Error'], 'Некорректный URL.')

    @patch('products.views.download_yaml_from_url')
    def test_download_request_exception(self, mocked_download):
        from requests.exceptions import ConnectionError

        mocked_download.side_effect = ConnectionError()

        response = self.client.post(
            '/api/partner/update/',
            {'url': 'https://example.com/price.yaml'},
        )

        self.assertEqual(response.status_code, 502)
        self.assertEqual(
            response.data['Error'],
            'Не удалось скачать файл.',
        )

    @patch('products.views.import_from_yaml_stream')
    @patch('products.views.download_yaml_from_url')
    def test_import_invalid_yaml(self, mocked_download, mocked_import):
        from products.services.exceptions import InvalidYamlError

        mocked_download.return_value = b'shop: Test'
        mocked_import.side_effect = InvalidYamlError('Ошибка YAML')

        response = self.client.post(
            '/api/partner/update/',
            {'url': 'https://example.com/price.yaml'},
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data['Error'], 'Ошибка YAML')

    @patch('products.views.import_from_yaml_stream')
    @patch('products.views.download_yaml_from_url')
    def test_import_validation_error(self, mocked_download, mocked_import):
        from products.services.exceptions import ImportValidationError

        mocked_download.return_value = b'shop: Test'
        mocked_import.side_effect = ImportValidationError('Ошибка данных')

        response = self.client.post(
            '/api/partner/update/',
            {'url': 'https://example.com/price.yaml'},
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data['Error'], 'Ошибка данных')

    @patch('products.views.import_from_yaml_stream')
    @patch('products.views.download_yaml_from_url')
    def test_product_import_error(self, mocked_download, mocked_import):
        from products.services.exceptions import ProductImportError

        mocked_download.return_value = b'shop: Test'
        mocked_import.side_effect = ProductImportError('Ошибка импорта')

        response = self.client.post(
            '/api/partner/update/',
            {'url': 'https://example.com/price.yaml'},
        )

        self.assertEqual(response.status_code, 500)
        self.assertEqual(response.data['Error'], 'Ошибка импорта')



class PartnerUploadErrorTestCase(APITestCase):

    def setUp(self):
        self.user = User.objects.create_user(
            email='upload_error@test.ru',
            password='TestPass123!',
            type='shop',
            is_active=True,
            username='upload_error',
        )
        token = Token.objects.create(user=self.user)
        self.client.credentials(
            HTTP_AUTHORIZATION=f'Token {token.key}'
        )

    def test_empty_file(self):
        from django.core.files.uploadedfile import SimpleUploadedFile

        uploaded = SimpleUploadedFile(
            'empty.yaml', b'', content_type='application/x-yaml'
        )

        response = self.client.post(
            '/api/partner/upload/',
            {'file': uploaded},
            format='multipart',
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data['Error'], 'Файл пустой.')

    @patch('products.views.import_from_yaml_stream')
    def test_invalid_yaml(self, mocked_import):
        from django.core.files.uploadedfile import SimpleUploadedFile
        from products.services.exceptions import InvalidYamlError

        mocked_import.side_effect = InvalidYamlError('Ошибка YAML')

        uploaded = SimpleUploadedFile(
            'price.yaml', b'shop: Test',
            content_type='application/x-yaml',
        )

        response = self.client.post(
            '/api/partner/upload/',
            {'file': uploaded},
            format='multipart',
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data['Error'], 'Ошибка YAML')

    @patch('products.views.import_from_yaml_stream')
    def test_import_validation_error(self, mocked_import):
        from django.core.files.uploadedfile import SimpleUploadedFile
        from products.services.exceptions import ImportValidationError

        mocked_import.side_effect = ImportValidationError('Ошибка данных')

        uploaded = SimpleUploadedFile(
            'price.yaml', b'shop: Test',
            content_type='application/x-yaml',
        )

        response = self.client.post(
            '/api/partner/upload/',
            {'file': uploaded},
            format='multipart',
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data['Error'], 'Ошибка данных')

    @patch('products.views.import_from_yaml_stream')
    def test_product_import_error(self, mocked_import):
        from django.core.files.uploadedfile import SimpleUploadedFile
        from products.services.exceptions import ProductImportError

        mocked_import.side_effect = ProductImportError('Ошибка импорта')

        uploaded = SimpleUploadedFile(
            'price.yaml', b'shop: Test',
            content_type='application/x-yaml',
        )

        response = self.client.post(
            '/api/partner/upload/',
            {'file': uploaded},
            format='multipart',
        )

        self.assertEqual(response.status_code, 500)
        self.assertEqual(response.data['Error'], 'Ошибка импорта')

    @patch('products.views.import_from_yaml_stream')
    def test_successful_upload(self, mocked_import):
        from django.core.files.uploadedfile import SimpleUploadedFile
        from unittest.mock import Mock

        stats = Mock()
        stats.as_dict.return_value = {'created': 1}
        mocked_import.return_value = stats

        uploaded = SimpleUploadedFile(
            'price.yaml', b'shop: Test',
            content_type='application/x-yaml',
        )

        response = self.client.post(
            '/api/partner/upload/',
            {'file': uploaded},
            format='multipart',
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data['Status'])
        mocked_import.assert_called_once_with(
            self.user, b'shop: Test'
        )

    
    def test_file_not_provided(self):
        """Проверяем ответ при отсутствии файла."""

        response = self.client.post(
            '/api/partner/upload/',
            {},
            format='multipart',
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            response.data['Error'],
            'Файл не передан (поле "file").',
        )

    def test_file_size_limit(self):
        """Файл больше 5 МБ отклоняется."""

        from django.core.files.uploadedfile import SimpleUploadedFile
        from products.views import MAX_YAML_SIZE

        uploaded = SimpleUploadedFile(
            'large.yaml',
            b'x' * (MAX_YAML_SIZE + 1),
            content_type='application/x-yaml',
        )

        response = self.client.post(
            '/api/partner/upload/',
            {'file': uploaded},
            format='multipart',
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn('большой', response.data['Error'])


    def test_file_exceeds_limit_during_chunk_reading(self):
        """Проверяем превышение лимита непосредственно при чтении."""

        from django.core.files.uploadedfile import SimpleUploadedFile
        from rest_framework.test import APIRequestFactory, force_authenticate
        from products.views import PartnerUpdateFileView, MAX_YAML_SIZE

        uploaded = SimpleUploadedFile(
            'large.yaml',
            b'x' * (MAX_YAML_SIZE + 1),
            content_type='application/x-yaml',
        )

        # Занижаем размер файла, чтобы пройти предварительную проверку.
        uploaded.size = 1

        # Создаём запрос без multipart-кодирования файла.
        factory = APIRequestFactory()
        request = factory.post(
            '/api/partner/upload/',
            {},
            format='multipart',
        )

        # Передаём файл непосредственно в FILES.
        request.FILES['file'] = uploaded
        force_authenticate(request, user=self.user)

        response = PartnerUpdateFileView.as_view()(request)

        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            response.data['Error'],
            'Файл превышает ограничение 5 МБ.',
        )
