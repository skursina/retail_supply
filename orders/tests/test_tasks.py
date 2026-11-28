
from unittest.mock import patch

from django.test import TestCase

from users.models import User, Shop, Contact
from products.models import Category, Product, ProductInfo
from orders.models import Order, OrderItem

from orders.tasks import (
    send_order_confirmed_to_buyer_task,
    send_new_order_to_admins_task,
    send_status_changed_to_buyer_task,
)


class OrderTasksTestCase(TestCase):

    def setUp(self):
        self.buyer = User.objects.create_user(
            email='buyer@test.ru',
            password='BuyerPass123!',
            type='buyer',
            is_active=True,
            username='buyer',
        )

        self.shop = Shop.objects.create(name='Test Shop')

        category = Category.objects.create(name='Phones')
        category.shops.add(self.shop)

        product = Product.objects.create(
            name='Test Smartphone',
            category=category,
        )

        info = ProductInfo.objects.create(
            product=product,
            shop=self.shop,
            external_id=1,
            quantity=10,
            price=1000,
            price_rrc=1200,
        )

        contact = Contact.objects.create(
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
            contact=contact,
        )

        OrderItem.objects.create(
            order=self.order,
            product_info=info,
            quantity=2,
            price_at_purchase=900,
        )

    def test_all_tasks_send_emails_successfully(self):
        task_cases = [
            (
                send_order_confirmed_to_buyer_task,
                'orders.tasks.send_order_confirmed_to_buyer',
            ),
            (
                send_new_order_to_admins_task,
                'orders.tasks.send_new_order_to_admins',
            ),
            (
                send_status_changed_to_buyer_task,
                'orders.tasks.send_status_changed_to_buyer',
            ),
        ]

        for task, sender_path in task_cases:
            with self.subTest(task=task.name):
                with patch(sender_path, return_value=True) as sender:
                    result = task.apply(
                        args=[self.order.pk],
                        throw=True,
                    )

                self.assertTrue(result.result)
                sender.assert_called_once()

                sent_order = sender.call_args.args[0]

                self.assertEqual(
                    sent_order.pk,
                    self.order.pk,
                )

    def test_all_tasks_return_false_for_missing_order(self):
        task_cases = [
            (
                send_order_confirmed_to_buyer_task,
                'orders.tasks.send_order_confirmed_to_buyer',
            ),
            (
                send_new_order_to_admins_task,
                'orders.tasks.send_new_order_to_admins',
            ),
            (
                send_status_changed_to_buyer_task,
                'orders.tasks.send_status_changed_to_buyer',
            ),
        ]

        missing_order_id = 999999

        for task, sender_path in task_cases:
            with self.subTest(task=task.name):
                with patch(sender_path) as sender:
                    result = task.apply(
                        args=[missing_order_id],
                        throw=True,
                    )

                self.assertFalse(result.result)
                sender.assert_not_called()

    def test_all_tasks_retry_when_email_fails(self):
        task_cases = [
            (
                send_order_confirmed_to_buyer_task,
                'orders.tasks.send_order_confirmed_to_buyer',
            ),
            (
                send_new_order_to_admins_task,
                'orders.tasks.send_new_order_to_admins',
            ),
            (
                send_status_changed_to_buyer_task,
                'orders.tasks.send_status_changed_to_buyer',
            ),
        ]

        for task, sender_path in task_cases:
            with self.subTest(task=task.name):
                with patch(
                    sender_path,
                    return_value=False,
                ):
                    with patch.object(
                        task,
                        'retry',
                        side_effect=RuntimeError('retry requested'),
                    ) as retry:

                        with self.assertRaisesRegex(
                            RuntimeError,
                            'retry requested',
                        ):
                            task.apply(
                                args=[self.order.pk],
                                throw=True,
                            )

                retry.assert_called_once()
