
import logging
from unittest.mock import patch

from django.core import mail
from django.test import TestCase

from users.models import User, Shop, Contact
from products.models import Category, Product, ProductInfo
from orders.models import Order, OrderItem

from orders.services.emails import (
    send_order_confirmed_to_buyer,
    send_new_order_to_admins,
    send_status_changed_to_buyer,
)


class OrderEmailTestCase(TestCase):

    def setUp(self):
        self.buyer = User.objects.create_user(
            email='buyer@test.ru',
            password='BuyerPass123!',
            type='buyer',
            is_active=True,
            username='buyer',
        )

        self.admin = User.objects.create_user(
            email='admin@test.ru',
            password='AdminPass123!',
            type='buyer',
            is_active=True,
            is_staff=True,
            is_superuser=True,
            username='admin',
        )

        self.shop = Shop.objects.create(name='Test Shop')

        category = Category.objects.create(name='Phones')
        category.shops.add(self.shop)

        product = Product.objects.create(
            name='Test Smartphone',
            category=category,
        )

        self.info = ProductInfo.objects.create(
            product=product,
            shop=self.shop,
            external_id=1,
            quantity=10,
            price=1000,
            price_rrc=1200,
        )

        self.contact = Contact.objects.create(
            user=self.buyer,
            type='address',
            city='Moscow',
            street='Lenina',
            house='1',
            phone='+79990000000',
        )

        self.order = Order.objects.create(
            user=self.buyer,
            state='new',
            contact=self.contact,
        )

        self.item = OrderItem.objects.create(
            order=self.order,
            product_info=self.info,
            quantity=2,
            price_at_purchase=900,
        )

    def test_order_confirmed_email(self):
        result = send_order_confirmed_to_buyer(self.order)

        self.assertTrue(result)
        self.assertEqual(len(mail.outbox), 1)

        message = mail.outbox[0]

        self.assertEqual(
            message.subject,
            f'Заказ №{self.order.id} подтверждён',
        )

        self.assertEqual(
            message.to,
            ['buyer@test.ru'],
        )

        self.assertIn('Test Smartphone', message.body)
        self.assertIn('900 × 2 = 1800', message.body)
        self.assertIn('Moscow', message.body)

    def test_order_email_uses_current_price_if_purchase_price_missing(self):
        self.item.price_at_purchase = None
        self.item.save(update_fields=['price_at_purchase'])

        result = send_order_confirmed_to_buyer(self.order)

        self.assertTrue(result)
        self.assertIn('1000 × 2 = 2000', mail.outbox[0].body)

    def test_new_order_email_to_active_admins(self):
        inactive_admin = User.objects.create_user(
            email='inactive@test.ru',
            password='AdminPass123!',
            type='buyer',
            is_active=False,
            is_staff=True,
            is_superuser=True,
            username='inactive_admin',
        )

        result = send_new_order_to_admins(self.order)

        self.assertTrue(result)
        self.assertEqual(len(mail.outbox), 1)

        self.assertEqual(
            mail.outbox[0].to,
            ['admin@test.ru'],
        )

        self.assertNotIn(
            inactive_admin.email,
            mail.outbox[0].to,
        )

        self.assertIn('buyer@test.ru', mail.outbox[0].body)
        self.assertIn('Test Smartphone', mail.outbox[0].body)

    def test_new_order_email_without_admins(self):
        self.admin.is_active = False
        self.admin.save(update_fields=['is_active'])

        with self.assertLogs(
            'orders.services.emails',
            level='WARNING',
        ):
            result = send_new_order_to_admins(self.order)

        self.assertTrue(result)
        self.assertEqual(len(mail.outbox), 0)

    def test_status_changed_email(self):
        self.order.state = 'confirmed'
        self.order.save(update_fields=['state'])

        result = send_status_changed_to_buyer(self.order)

        self.assertTrue(result)
        self.assertEqual(len(mail.outbox), 1)

        self.assertIn(
            'Подтверждён',
            mail.outbox[0].subject,
        )

        self.assertEqual(
            mail.outbox[0].to,
            ['buyer@test.ru'],
        )

        self.assertIn('Test Smartphone', mail.outbox[0].body)

    def test_email_functions_handle_smtp_errors(self):
        with patch(
            'orders.services.emails.send_mail',
            side_effect=OSError('SMTP unavailable'),
        ):
            with self.assertLogs(
                'orders.services.emails',
                level='ERROR',
            ):
                self.assertFalse(
                    send_order_confirmed_to_buyer(self.order)
                )

                self.assertFalse(
                    send_new_order_to_admins(self.order)
                )

                self.assertFalse(
                    send_status_changed_to_buyer(self.order)
                )
