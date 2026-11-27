from django.db.models import ProtectedError
from django.test import TestCase

from users.models import User, Shop
from products.models import Category, Product, ProductInfo
from orders.models import Order, OrderItem


class ProductInfoProtectTestCase(TestCase):

    def setUp(self):
        self.user = User.objects.create_user(
            email='t@t.ru', password='x', type='buyer',
            is_active=True, username='t',
        )
        self.shop_user = User.objects.create_user(
            email='s@t.ru', password='x', type='shop',
            is_active=True, username='s',
        )
        self.shop = Shop.objects.create(name='S1', user=self.shop_user)
        cat = Category.objects.create(name='C1'); cat.shops.add(self.shop)
        prod = Product.objects.create(name='P', category=cat)
        self.info = ProductInfo.objects.create(
            product=prod, shop=self.shop, external_id=1,
            quantity=10, price=100, price_rrc=120,
        )
        order = Order.objects.create(user=self.user, state='new')
        OrderItem.objects.create(order=order, product_info=self.info, quantity=1)

    def test_cannot_delete_product_info_in_orders(self):
        with self.assertRaises(ProtectedError):
            self.info.delete()