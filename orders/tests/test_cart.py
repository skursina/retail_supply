from django.test import TestCase

from users.models import User, Shop
from products.models import Category, Product, ProductInfo
from orders.models import Order, OrderItem
from orders.services.cart import (
    add_to_cart, get_or_create_basket, remove_cart_item, update_cart_item,
)
from orders.services.exceptions import CartError


class CartServiceTestCase(TestCase):

    def setUp(self):
        self.buyer = User.objects.create_user(
            email='b@t.ru', password='x', type='buyer',
            is_active=True, username='b',
        )
        self.shop_user = User.objects.create_user(
            email='s@t.ru', password='x', type='shop',
            is_active=True, username='s',
        )
        self.shop = Shop.objects.create(name='S1', user=self.shop_user)
        cat = Category.objects.create(name='C1')
        cat.shops.add(self.shop)
        prod = Product.objects.create(name='P', category=cat)
        self.info = ProductInfo.objects.create(
            product=prod, shop=self.shop, external_id=1,
            quantity=10, price=100, price_rrc=120,
        )

    def test_basket_created_lazily(self):
        self.assertEqual(Order.objects.filter(state='basket').count(), 0)
        get_or_create_basket(self.buyer)
        self.assertEqual(Order.objects.filter(state='basket').count(), 1)
        get_or_create_basket(self.buyer)
        self.assertEqual(Order.objects.filter(state='basket').count(), 1)

    def test_add_to_cart_creates_item(self):
        item = add_to_cart(self.buyer, self.info.id, 2)
        self.assertEqual(item.quantity, 2)

    def test_add_to_cart_accumulates_quantity(self):
        add_to_cart(self.buyer, self.info.id, 2)
        item = add_to_cart(self.buyer, self.info.id, 3)
        self.assertEqual(item.quantity, 5)

    def test_add_to_cart_exceeds_stock_raises(self):
        with self.assertRaises(CartError):
            add_to_cart(self.buyer, self.info.id, 11)

    def test_add_to_cart_zero_quantity_raises(self):
        with self.assertRaises(CartError):
            add_to_cart(self.buyer, self.info.id, 0)

    def test_add_to_closed_shop_raises(self):
        self.shop.state = False
        self.shop.save()
        with self.assertRaises(CartError):
            add_to_cart(self.buyer, self.info.id, 1)

    def test_update_cart_item(self):
        item = add_to_cart(self.buyer, self.info.id, 2)
        updated = update_cart_item(self.buyer, item.id, 5)
        self.assertEqual(updated.quantity, 5)

    def test_update_exceeds_stock_raises(self):
        item = add_to_cart(self.buyer, self.info.id, 2)
        with self.assertRaises(CartError):
            update_cart_item(self.buyer, item.id, 50)

    def test_remove_cart_item(self):
        item = add_to_cart(self.buyer, self.info.id, 2)
        remove_cart_item(self.buyer, item.id)
        self.assertFalse(OrderItem.objects.filter(pk=item.id).exists())

    
    def test_add_nonexistent_product_raises(self):
        """Добавление несуществующего товара."""

        with self.assertRaises(CartError):
            add_to_cart(self.buyer, 999999, 1)

    def test_add_to_cart_accumulated_quantity_exceeds_stock(self):
        """Повторное добавление превышает общий остаток."""

        add_to_cart(self.buyer, self.info.id, 8)

        with self.assertRaises(CartError):
            add_to_cart(self.buyer, self.info.id, 3)

        item = OrderItem.objects.get(
            product_info=self.info,
            order__user=self.buyer,
        )
        self.assertEqual(item.quantity, 8)

    def test_update_cart_item_zero_quantity_raises(self):
        """Нельзя установить нулевое количество."""

        item = add_to_cart(self.buyer, self.info.id, 2)

        with self.assertRaises(CartError):
            update_cart_item(self.buyer, item.id, 0)

    def test_update_nonexistent_cart_item_raises(self):
        """Изменение несуществующей позиции."""

        with self.assertRaises(CartError):
            update_cart_item(self.buyer, 999999, 2)

    def test_remove_nonexistent_cart_item_raises(self):
        """Удаление несуществующей позиции."""

        with self.assertRaises(CartError):
            remove_cart_item(self.buyer, 999999)
