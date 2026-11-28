
from types import SimpleNamespace

from django.test import TestCase

from users.models import User, Shop
from products.models import Category, Product, ProductInfo
from orders.models import Order, OrderItem
from orders.serializers import (
    CartItemSerializer,
    CartSerializer,
    OrderSerializer,
)

class OrderSerializersTestCase(TestCase):

    def setUp(self):
        self.buyer = User.objects.create_user(
            email='buyer@test.ru',
            password='test123',
            type='buyer',
            is_active=True,
        )

        self.category = Category.objects.create(
            name='Смартфоны',
        )

        self.product = Product.objects.create(
            name='iPhone',
            category=self.category,
        )

        self.shop_user = User.objects.create_user(
            email='shop@test.ru',
            password='test123',
            type='shop',
            is_active=True,
        )

        self.shop = Shop.objects.create(
            name='Test Shop',
            user=self.shop_user,
        )

        self.info = ProductInfo.objects.create(
            product=self.product,
            shop=self.shop,
            external_id=1,
            quantity=10,
            price=100,
            price_rrc=120,
        )

    def test_cart_item_uses_current_price(self):
        """Корзина использует актуальную цену товара."""

        order = Order.objects.create(
            user=self.buyer,
            state='basket',
        )

        item = OrderItem.objects.create(
            order=order,
            product_info=self.info,
            quantity=2,
        )

        data = CartItemSerializer(item).data

        self.assertEqual(data['price'], 100)
        self.assertEqual(data['sum'], 200)

    def test_order_serializer_without_request_context(self):
        """Без request сериализатор показывает все позиции."""

        order = Order.objects.create(
            user=self.buyer,
            state='new',
        )

        OrderItem.objects.create(
            order=order,
            product_info=self.info,
            quantity=2,
            price_at_purchase=80,
        )

        data = OrderSerializer(order).data

        self.assertEqual(len(data['items']), 1)
        self.assertEqual(data['total_sum'], 160)

    def test_shop_without_shop_sees_no_items(self):
        """Поставщик без магазина не видит позиции заказа."""

        order = Order.objects.create(
            user=self.buyer,
            state='new',
        )

        OrderItem.objects.create(
            order=order,
            product_info=self.info,
            quantity=2,
            price_at_purchase=80,
        )

        shop_without_profile = User.objects.create_user(
            email='shop_without_profile@test.ru',
            password='test123',
            type='shop',
            is_active=True,
        )

        request = SimpleNamespace(
            user=shop_without_profile,
        )

        data = OrderSerializer(
            order,
            context={'request': request},
        ).data

        self.assertEqual(data['items'], [])
        self.assertEqual(data['total_sum'], 0)


    def test_cart_serializer_counts_items(self):
        """Проверяем подсчёт количества товаров в корзине."""

        order = Order.objects.create(
            user=self.buyer,
            state='basket',
        )

        OrderItem.objects.create(
            order=order,
            product_info=self.info,
            quantity=3,
        )

        data = CartSerializer(order).data

        self.assertEqual(data['items_count'], 3)

    def test_admin_sees_all_order_items(self):
        """Администратор видит все позиции заказа."""

        order = Order.objects.create(
            user=self.buyer,
            state='new',
        )

        OrderItem.objects.create(
            order=order,
            product_info=self.info,
            quantity=2,
            price_at_purchase=80,
        )

        admin = User.objects.create_superuser(
            email='admin_serializer@test.ru',
            password='test123',
        )

        request = SimpleNamespace(user=admin)

        data = OrderSerializer(
            order,
            context={'request': request},
        ).data

        self.assertEqual(len(data['items']), 1)
        self.assertEqual(data['total_sum'], 160)

    def test_shop_sees_only_own_items(self):
        """Поставщик видит только товары своего магазина."""

        other_shop_user = User.objects.create_user(
            email='other_shop@test.ru',
            password='test123',
            type='shop',
            is_active=True,
        )

        other_shop = Shop.objects.create(
            name='Other Shop',
            user=other_shop_user,
        )

        other_category = Category.objects.create(
            name='Other Category',
        )

        other_product = Product.objects.create(
            name='Samsung',
            category=other_category,
        )

        other_info = ProductInfo.objects.create(
            product=other_product,
            shop=other_shop,
            external_id=2,
            quantity=10,
            price=200,
            price_rrc=220,
        )

        order = Order.objects.create(
            user=self.buyer,
            state='new',
        )

        OrderItem.objects.create(
            order=order,
            product_info=self.info,
            quantity=2,
            price_at_purchase=80,
        )

        OrderItem.objects.create(
            order=order,
            product_info=other_info,
            quantity=1,
            price_at_purchase=200,
        )

        request = SimpleNamespace(user=self.shop_user)

        data = OrderSerializer(
            order,
            context={'request': request},
        ).data

        self.assertEqual(len(data['items']), 1)
        self.assertEqual(data['items'][0]['product_info'], self.info.id)
        self.assertEqual(data['total_sum'], 160)

    def test_buyer_sees_all_order_items(self):
        """Покупатель видит все позиции своего заказа."""

        order = Order.objects.create(
            user=self.buyer,
            state='new',
        )

        OrderItem.objects.create(
            order=order,
            product_info=self.info,
            quantity=2,
            price_at_purchase=80,
        )

        request = SimpleNamespace(user=self.buyer)

        data = OrderSerializer(
            order,
            context={'request': request},
        ).data

        self.assertEqual(len(data['items']), 1)
        self.assertEqual(data['total_sum'], 160)
