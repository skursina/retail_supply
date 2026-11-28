
from unittest.mock import patch

from django.test import TestCase

from users.models import User, Shop
from products.models import Category, Product, ProductInfo
from orders.models import Order, OrderItem
from orders.services.status import (
    change_order_status,
    OrderStatusError,
)


class OrderStatusServiceTestCase(TestCase):

    def setUp(self):
        self.buyer = User.objects.create_user(
            email='buyer_status@test.ru',
            password='x',
            type='buyer',
            is_active=True,
            username='buyer_status',
        )

        self.shop_user = User.objects.create_user(
            email='shop_status@test.ru',
            password='x',
            type='shop',
            is_active=True,
            username='shop_status',
        )

        self.shop = Shop.objects.create(
            name='Status Shop',
            user=self.shop_user,
        )

        self.category = Category.objects.create(
            name='Status Category',
        )
        self.category.shops.add(self.shop)

        self.product = Product.objects.create(
            name='Status Product',
            category=self.category,
        )

        self.info = ProductInfo.objects.create(
            product=self.product,
            shop=self.shop,
            external_id=100,
            quantity=10,
            price=100,
            price_rrc=120,
        )

    def create_order(self, state='new', with_item=True):
        order = Order.objects.create(
            user=self.buyer,
            state=state,
        )

        if with_item:
            OrderItem.objects.create(
                order=order,
                product_info=self.info,
                quantity=2,
                price_at_purchase=100,
            )

        return order

    def test_missing_order_raises_error(self):
        """Несуществующий заказ."""

        with self.assertRaisesMessage(
            OrderStatusError,
            'Заказ не найден.',
        ):
            change_order_status(999999, 'confirmed')

    def test_basket_status_cannot_be_changed(self):
        """Нельзя менять статус корзины."""

        order = self.create_order(
            state='basket',
        )

        with self.assertRaisesMessage(
            OrderStatusError,
            'Нельзя менять статус корзины.',
        ):
            change_order_status(order.pk, 'confirmed')

    def test_canceled_order_cannot_be_changed(self):
        """Нельзя изменить уже отменённый заказ."""

        order = self.create_order(
            state='canceled',
        )

        with self.assertRaisesMessage(
            OrderStatusError,
            'Нельзя изменить статус уже отменённого заказа.',
        ):
            change_order_status(order.pk, 'confirmed')

    def test_empty_order_cannot_be_canceled(self):
        """Нельзя отменить заказ без товарных позиций."""

        order = self.create_order(
            state='new',
            with_item=False,
        )

        with self.assertRaisesMessage(
            OrderStatusError,
            'Нельзя отменить заказ без товарных позиций.',
        ):
            change_order_status(order.pk, 'canceled')

    def test_cancel_fails_if_product_info_is_missing(self):
        """Ошибка, если не удалось найти все предложения заказа."""

        order = self.create_order(state='new')

        with patch(
            'orders.services.status.ProductInfo.objects.select_for_update',
            return_value=ProductInfo.objects.none(),
        ):
            with self.assertRaisesMessage(
                OrderStatusError,
                'Не удалось найти все товары заказа.',
            ):
                change_order_status(order.pk, 'canceled')

        order.refresh_from_db()
        self.info.refresh_from_db()

        self.assertEqual(order.state, 'new')
        self.assertEqual(self.info.quantity, 10)
