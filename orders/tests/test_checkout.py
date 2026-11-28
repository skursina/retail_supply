from django.test import TestCase
from unittest.mock import patch

from users.models import User, Shop, Contact
from products.models import Category, Product, ProductInfo
from orders.models import Order
from orders.services.cart import add_to_cart
from orders.services.checkout import confirm_order
from orders.services.exceptions import CheckoutError
from orders.services.status import (
    change_order_status,
    OrderStatusError,
)

class CheckoutServiceTestCase(TestCase):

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
        prod = Product.objects.create(name='Phone', category=cat)
        self.info = ProductInfo.objects.create(
            product=prod, shop=self.shop, external_id=1,
            quantity=10, price=100, price_rrc=120,
        )
        self.address = Contact.objects.create(
            user=self.buyer, type='address',
            city='Moscow', street='Lenina', house='1', phone='+7999',
        )
        self.phone = Contact.objects.create(
            user=self.buyer, type='phone', phone='+79991112233',
        )

    def test_confirm_empty_cart_raises(self):
        with self.assertRaises(CheckoutError):
            confirm_order(self.buyer, self.address.id)

    def test_confirm_works_and_decrements_quantity(self):
        add_to_cart(self.buyer, self.info.id, 3)
        order = confirm_order(self.buyer, self.address.id)
        self.info.refresh_from_db()
        self.assertEqual(self.info.quantity, 7)
        self.assertEqual(order.state, 'new')
        self.assertEqual(order.contact_id, self.address.id)

    def test_confirm_with_phone_contact_raises(self):
        add_to_cart(self.buyer, self.info.id, 1)
        with self.assertRaises(CheckoutError):
            confirm_order(self.buyer, self.phone.id)

    def test_confirm_with_foreign_contact_raises(self):
        other = User.objects.create_user(
            email='o@t.ru', password='x', type='buyer',
            is_active=True, username='o',
        )
        foreign = Contact.objects.create(
            user=other, type='address', city='X', street='Y',
            house='1', phone='+7000',
        )
        add_to_cart(self.buyer, self.info.id, 1)
        with self.assertRaises(CheckoutError):
            confirm_order(self.buyer, foreign.id)

    def test_confirm_when_shop_closed_raises(self):
        add_to_cart(self.buyer, self.info.id, 1)
        self.shop.state = False
        self.shop.save()
        with self.assertRaises(CheckoutError):
            confirm_order(self.buyer, self.address.id)

    def test_unique_basket_per_user(self):
        from django.db.utils import IntegrityError
        from orders.models import Order
        from orders.services.cart import get_or_create_basket

        get_or_create_basket(self.buyer)
        with self.assertRaises(IntegrityError):
            Order.objects.create(user=self.buyer, state='basket')

    
    def test_confirm_existing_empty_basket_raises(self):
        """Существующая, но пустая корзина не оформляется."""

        Order.objects.create(
            user=self.buyer,
            state='basket',
        )

        with self.assertRaises(CheckoutError):
            confirm_order(
                self.buyer,
                self.address.id,
            )

        basket = Order.objects.get(
            user=self.buyer,
            state='basket',
        )
        self.assertEqual(basket.state, 'basket')

    def test_confirm_when_stock_becomes_insufficient(self):
        """Остаток уменьшился после добавления товара в корзину."""

        add_to_cart(self.buyer, self.info.id, 3)

        self.info.quantity = 2
        self.info.save(update_fields=['quantity'])

        with self.assertRaises(CheckoutError):
            confirm_order(
                self.buyer,
                self.address.id,
            )

        self.info.refresh_from_db()

        basket = Order.objects.get(
            user=self.buyer,
            state='basket',
        )

        item = basket.ordered_items.get()

        self.assertEqual(self.info.quantity, 2)
        self.assertEqual(basket.state, 'basket')
        self.assertIsNone(item.price_at_purchase)

    
    def test_confirm_without_available_shop_ids_raises(self):
        """Не удалось определить магазины товаров."""

        add_to_cart(self.buyer, self.info.id, 1)

        with patch(
            'orders.services.checkout.ProductInfo.objects.filter'
        ) as mocked_filter:

            mocked_filter.return_value.values_list.return_value = []

            with self.assertRaisesRegex(
                CheckoutError,
                'Товары заказа недоступны',
            ):
                confirm_order(self.buyer, self.address.id)

    def test_confirm_when_shop_disappears_during_lock_raises(self):
        """Магазин отсутствует после блокировки."""

        add_to_cart(self.buyer, self.info.id, 1)

        with patch(
            'orders.services.checkout.Shop.objects.select_for_update'
        ) as mocked_lock:

            mocked_lock.return_value.filter.return_value.order_by.return_value = []

            with self.assertRaisesRegex(
                CheckoutError,
                'Один из магазинов больше недоступен',
            ):
                confirm_order(self.buyer, self.address.id)

    def test_confirm_when_product_disappears_during_lock_raises(self):
        """Товарное предложение отсутствует после блокировки."""

        add_to_cart(self.buyer, self.info.id, 1)

        with patch(
            'orders.services.checkout.ProductInfo.objects.select_for_update'
        ) as mocked_lock:

            mocked_lock.return_value.filter.return_value.select_related.return_value.order_by.return_value = []

            with self.assertRaisesRegex(
                CheckoutError,
                'Один из товаров больше недоступен',
            ):
                confirm_order(self.buyer, self.address.id)

    def test_confirm_when_product_shop_changes_during_lock_raises(self):
        """Принадлежность товара магазину изменилась."""

        add_to_cart(self.buyer, self.info.id, 1)

        other_user = User.objects.create_user(
            email='other_shop@test.ru',
            password='x',
            type='shop',
            is_active=True,
            username='other_shop',
        )

        other_shop = Shop.objects.create(
            name='Other Shop',
            user=other_user,
        )

        # Получаем товарное предложение и имитируем
        # изменение его принадлежности другому магазину.
        changed_info = ProductInfo.objects.get(
            pk=self.info.pk,
        )
        changed_info.shop_id = other_shop.pk

        with patch(
            'orders.services.checkout.ProductInfo.objects.select_for_update'
        ) as mocked_lock:

            mocked_lock.return_value.filter.return_value.select_related.return_value.order_by.return_value = [
                changed_info
            ]

            with self.assertRaisesRegex(
                CheckoutError,
                'Изменились данные магазинов',
            ):
                confirm_order(self.buyer, self.address.id)


class OrderCancellationTestCase(CheckoutServiceTestCase):

    def test_cancel_order_returns_stock(self):
        """При отмене заказа товар возвращается на склад."""

        add_to_cart(self.buyer, self.info.id, 3)
        order = confirm_order(self.buyer, self.address.id)

        self.info.refresh_from_db()
        self.assertEqual(self.info.quantity, 7)

        order, changed = change_order_status(
            order.id, 'canceled'
        )

        self.info.refresh_from_db()
        order.refresh_from_db()

        self.assertTrue(changed)
        self.assertEqual(self.info.quantity, 10)
        self.assertEqual(order.state, 'canceled')

    def test_repeated_cancel_does_not_return_stock_twice(self):
        """Повторная отмена не должна повторно увеличивать остаток."""

        add_to_cart(self.buyer, self.info.id, 3)
        order = confirm_order(self.buyer, self.address.id)

        change_order_status(order.id, 'canceled')

        self.info.refresh_from_db()
        self.assertEqual(self.info.quantity, 10)

        order, changed = change_order_status(
            order.id, 'canceled'
        )

        self.info.refresh_from_db()

        self.assertFalse(changed)
        self.assertEqual(self.info.quantity, 10)

    def test_sent_order_cannot_be_canceled(self):
        """Отправленный заказ нельзя отменить обычным способом."""

        add_to_cart(self.buyer, self.info.id, 2)
        order = confirm_order(self.buyer, self.address.id)

        order.state = 'sent'
        order.save(update_fields=['state'])

        self.info.refresh_from_db()
        self.assertEqual(self.info.quantity, 8)

        with self.assertRaises(OrderStatusError):
            change_order_status(order.id, 'canceled')

        self.info.refresh_from_db()
        order.refresh_from_db()

        self.assertEqual(self.info.quantity, 8)
        self.assertEqual(order.state, 'sent')

    def test_delivered_order_cannot_be_canceled(self):
        """Доставленный заказ нельзя отменить обычным способом."""

        add_to_cart(self.buyer, self.info.id, 2)
        order = confirm_order(self.buyer, self.address.id)

        order.state = 'delivered'
        order.save(update_fields=['state'])

        with self.assertRaises(OrderStatusError):
            change_order_status(order.id, 'canceled')

        self.info.refresh_from_db()
        order.refresh_from_db()

        self.assertEqual(self.info.quantity, 8)
        self.assertEqual(order.state, 'delivered')


    def test_order_price_is_preserved_after_product_price_change(self):
        """Изменение прайса не меняет стоимость оформленного заказа."""

        self.info.price = 1000
        self.info.save(update_fields=['price'])

        add_to_cart(self.buyer, self.info.id, 2)
        order = confirm_order(self.buyer, self.address.id)

        item = order.ordered_items.get()

        self.assertEqual(item.price_at_purchase, 1000)
        self.assertEqual(item.sum, 2000)
        self.assertEqual(order.total_sum, 2000)

        self.info.price = 1500
        self.info.save(update_fields=['price'])

        item.refresh_from_db()
        order.refresh_from_db()

        self.assertEqual(item.sum, 2000)
        self.assertEqual(order.total_sum, 2000)

    def test_cart_displays_current_product_price(self):
        """Корзина показывает актуальную цену поставщика."""

        self.info.price = 1000
        self.info.save(update_fields=['price'])

        add_to_cart(self.buyer, self.info.id, 2)

        basket = Order.objects.get(
            user=self.buyer,
            state='basket',
        )

        item = basket.ordered_items.get()

        self.assertEqual(item.sum, 2000)

        self.info.price = 1500
        self.info.save(update_fields=['price'])

        item.refresh_from_db()

        self.assertEqual(item.sum, 3000)
