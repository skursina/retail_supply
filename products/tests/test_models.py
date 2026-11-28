
from django.test import TestCase

from users.models import User, Shop
from products.models import (
    Category,
    Parameter,
    Product,
    ProductParameter,
    ProductInfo,
)


class ProductModelsStringTestCase(TestCase):

    def setUp(self):
        self.shop_user = User.objects.create_user(
            email='models@test.ru',
            password='x',
            type='shop',
            is_active=True,
            username='models_shop',
        )

        self.shop = Shop.objects.create(
            name='Test Shop',
            user=self.shop_user,
        )

        self.category = Category.objects.create(
            name='Смартфоны',
        )

        self.parameter = Parameter.objects.create(
            name='Цвет',
        )

        self.product = Product.objects.create(
            name='iPhone',
            category=self.category,
        )

    def test_category_str(self):
        self.assertEqual(str(self.category), 'Смартфоны')

    def test_parameter_str(self):
        self.assertEqual(str(self.parameter), 'Цвет')

    def test_product_str(self):
        self.assertEqual(str(self.product), 'iPhone')

    def test_product_parameter_str(self):
        product_parameter = ProductParameter.objects.create(
            product=self.product,
            parameter=self.parameter,
            value='Black',
        )

        self.assertEqual(
            str(product_parameter),
            'Цвет: Black',
        )

    def test_product_info_str(self):
        product_info = ProductInfo.objects.create(
            product=self.product,
            shop=self.shop,
            external_id=1,
            quantity=10,
            price=1000,
            price_rrc=1200,
        )

        self.assertEqual(
            str(product_info),
            'iPhone @ Test Shop — 1000',
        )

    
    def test_find_by_params_returns_matching_product(self):
        ProductParameter.objects.create(
            product=self.product,
            parameter=self.parameter,
            value='Black',
        )

        result = Product.find_by_params(
            name='iPhone',
            category=self.category,
            params={'Цвет': 'Black'},
        )

        self.assertEqual(result, self.product)

    def test_find_by_params_returns_none_for_different_parameters(self):
        ProductParameter.objects.create(
            product=self.product,
            parameter=self.parameter,
            value='Black',
        )

        result = Product.find_by_params(
            name='iPhone',
            category=self.category,
            params={'Цвет': 'White'},
        )

        self.assertIsNone(result)


