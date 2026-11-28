
from django.contrib import admin
from django.test import TestCase, RequestFactory
from django.contrib.auth import get_user_model

from products.models import (
    Category,
    Parameter,
    Product,
    ProductInfo,
    ProductParameter,
)
from products.admin import ProductAdmin, ProductInfoInline
from users.models import Shop


User = get_user_model()


class ProductAdminTestCase(TestCase):

    def setUp(self):
        self.factory = RequestFactory()

        self.shop_user = User.objects.create_user(
            email='shop@test.ru',
            password='x',
            type='shop',
            is_active=True,
            username='shop',
        )

        self.shop = Shop.objects.create(
            name='Shop 1',
            user=self.shop_user,
        )

        self.other_user = User.objects.create_user(
            email='other@test.ru',
            password='x',
            type='shop',
            is_active=True,
            username='other',
        )

        self.other_shop = Shop.objects.create(
            name='Shop 2',
            user=self.other_user,
        )

        self.category = Category.objects.create(name='Phones')

        self.product = Product.objects.create(
            name='iPhone',
            category=self.category,
        )

        self.other_product = Product.objects.create(
            name='Samsung',
            category=self.category,
        )

        self.info = ProductInfo.objects.create(
            product=self.product,
            shop=self.shop,
            external_id=1,
            quantity=10,
            price=100,
            price_rrc=120,
        )

        self.other_info = ProductInfo.objects.create(
            product=self.other_product,
            shop=self.other_shop,
            external_id=2,
            quantity=5,
            price=200,
            price_rrc=220,
        )

        self.product_admin = ProductAdmin(
            Product,
            admin.site,
        )

    def test_superuser_sees_all_products(self):
        """Суперпользователь видит все товары."""

        superuser = User.objects.create_user(
            email='admin@test.ru',
            password='x',
            username='admin',
            type='buyer',
            is_active=True,
            is_staff=True,
            is_superuser=True,
        )

        request = self.factory.get('/admin/products/product/')
        request.user = superuser

        queryset = self.product_admin.get_queryset(request)

        self.assertEqual(queryset.count(), 2)

    def test_shop_sees_only_own_products(self):
        """Поставщик видит только товары своего магазина."""

        request = self.factory.get('/admin/products/product/')
        request.user = self.shop_user

        queryset = self.product_admin.get_queryset(request)

        self.assertEqual(
            list(queryset),
            [self.product],
        )

    def test_user_without_shop_sees_no_products(self):
        """Пользователь без магазина не видит товары."""

        buyer = User.objects.create_user(
            email='buyer@test.ru',
            password='x',
            username='buyer',
            type='buyer',
            is_active=True,
        )

        request = self.factory.get('/admin/products/product/')
        request.user = buyer

        queryset = self.product_admin.get_queryset(request)

        self.assertEqual(queryset.count(), 0)

    def test_product_without_parameters_displays_dash(self):
        """У товара без параметров отображается прочерк."""

        result = self.product_admin.params_display(
            self.other_product,
        )

        self.assertEqual(result, '—')

    def test_product_with_parameters_displays_values(self):
        """Проверяем отображение характеристик товара."""

        color = Parameter.objects.create(name='Цвет')
        memory = Parameter.objects.create(name='Память')

        ProductParameter.objects.create(
            product=self.product,
            parameter=color,
            value='Black',
        )

        ProductParameter.objects.create(
            product=self.product,
            parameter=memory,
            value='128GB',
        )

        result = self.product_admin.params_display(
            self.product,
        )

        self.assertIn('Цвет: Black', result)
        self.assertIn('Память: 128GB', result)

    
    def test_product_info_inline_uses_select_related(self):
        """Проверяем загрузку магазина без дополнительных запросов."""

        inline = ProductInfoInline(
            Product,
            admin.site,
        )

        admin_user = User.objects.create_user(
            email='inline_admin@test.ru',
            password='x',
            username='inline_admin',
            type='buyer',
            is_active=True,
            is_staff=True,
            is_superuser=True,
        )

        request = self.factory.get('/admin/products/product/')
        request.user = admin_user

        queryset = inline.get_queryset(request)
        items = list(queryset)

        self.assertTrue(items)

        with self.assertNumQueries(0):
            shop_name = items[0].shop.name

        self.assertEqual(shop_name, 'Shop 1')

