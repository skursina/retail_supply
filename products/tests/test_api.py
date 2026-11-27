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
