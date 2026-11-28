
from unittest.mock import patch

from django.contrib import admin, messages
from django.test import TestCase, RequestFactory

from users.models import User, Shop
from products.models import Category, Product, ProductInfo
from orders.models import Order, OrderItem
from orders.admin import OrderAdmin
from orders.services.status import OrderStatusError


class OrderAdminTestCase(TestCase):

    def setUp(self):
        self.factory = RequestFactory()

        self.buyer = User.objects.create_user(
            email='buyer@test.ru',
            password='x',
            username='buyer',
            type='buyer',
            is_active=True,
        )

        self.shop_user = User.objects.create_user(
            email='shop@test.ru',
            password='x',
            username='shop',
            type='shop',
            is_active=True,
        )

        self.other_shop_user = User.objects.create_user(
            email='other@test.ru',
            password='x',
            username='other',
            type='shop',
            is_active=True,
        )

        self.shop = Shop.objects.create(
            name='Shop 1',
            user=self.shop_user,
        )

        self.other_shop = Shop.objects.create(
            name='Shop 2',
            user=self.other_shop_user,
        )

        category = Category.objects.create(name='Phones')

        product = Product.objects.create(
            name='iPhone',
            category=category,
        )

        other_product = Product.objects.create(
            name='Samsung',
            category=category,
        )

        self.info = ProductInfo.objects.create(
            product=product,
            shop=self.shop,
            external_id=1,
            quantity=10,
            price=100,
            price_rrc=120,
        )

        self.other_info = ProductInfo.objects.create(
            product=other_product,
            shop=self.other_shop,
            external_id=2,
            quantity=10,
            price=200,
            price_rrc=220,
        )

        self.order = Order.objects.create(
            user=self.buyer,
            state='new',
        )

        self.other_order = Order.objects.create(
            user=self.buyer,
            state='new',
        )

        self.empty_order = Order.objects.create(
            user=self.buyer,
            state='new',
        )

        OrderItem.objects.create(
            order=self.order,
            product_info=self.info,
            quantity=2,
            price_at_purchase=100,
        )

        OrderItem.objects.create(
            order=self.other_order,
            product_info=self.other_info,
            quantity=1,
            price_at_purchase=200,
        )

        self.order_admin = OrderAdmin(
            Order,
            admin.site,
        )

    def _request(self, user):
        request = self.factory.get('/admin/orders/order/')
        request.user = user
        return request

    def test_total_sum_display(self):
        """Проверяем отображение суммы заказа."""

        result = self.order_admin.total_sum_display(
            self.order,
        )

        self.assertEqual(result, 200)

    def test_superuser_sees_all_orders(self):
        """Суперпользователь видит все заказы."""

        admin_user = User.objects.create_superuser(
            email='admin@test.ru',
            password='x',
            username='admin',
        )

        request = self._request(admin_user)

        queryset = self.order_admin.get_queryset(request)

        self.assertEqual(queryset.count(), 3)

    def test_shop_sees_only_own_orders(self):
        """Поставщик видит только заказы со своими товарами."""

        request = self._request(self.shop_user)

        queryset = self.order_admin.get_queryset(request)

        self.assertEqual(
            list(queryset),
            [self.order],
        )

    def test_user_without_shop_sees_no_orders(self):
        """Пользователь без магазина не видит заказы."""

        request = self._request(self.buyer)

        queryset = self.order_admin.get_queryset(request)

        self.assertEqual(queryset.count(), 0)

    @patch('orders.admin.change_order_status')
    def test_bulk_set_state_with_success_and_skipped_orders(
        self,
        mocked_change,
    ):
        """Проверяем успешное изменение и пропуск заказов."""

        mocked_change.side_effect = [
            (self.order, True),
            (self.other_order, False),
            OrderStatusError('Недопустимый переход'),
        ]

        request = self._request(self.buyer)

        queryset = Order.objects.filter(
            pk__in=[
                self.order.pk,
                self.other_order.pk,
                self.empty_order.pk,
            ]
        ).order_by('pk')

        with patch.object(
            self.order_admin,
            'message_user',
        ) as mocked_message:

            self.order_admin._bulk_set_state(
                request,
                queryset,
                'confirmed',
                'Подтверждён',
            )

        self.assertEqual(mocked_change.call_count, 3)

        self.assertEqual(mocked_message.call_count, 2)

        self.assertEqual(
            mocked_message.call_args_list[0].args[1],
            f'Заказ №{self.empty_order.pk}: '
            'Недопустимый переход',
        )

        self.assertEqual(
            mocked_message.call_args_list[1].args[1],
            '1 заказов переведено в «Подтверждён». '
            'Пропущено: 2.',
        )

        self.assertEqual(
            mocked_message.call_args_list[1].args[2],
            messages.SUCCESS,
        )

    @patch('orders.admin.change_order_status')
    def test_bulk_set_state_when_all_orders_skipped(
        self,
        mocked_change,
    ):
        """Если ни один заказ не изменён, выводится предупреждение."""

        mocked_change.return_value = (self.order, False)

        request = self._request(self.buyer)

        queryset = Order.objects.filter(
            pk=self.order.pk,
        )

        with patch.object(
            self.order_admin,
            'message_user',
        ) as mocked_message:

            self.order_admin._bulk_set_state(
                request,
                queryset,
                'confirmed',
                'Подтверждён',
            )

        mocked_message.assert_called_once()

        self.assertEqual(
            mocked_message.call_args.args[2],
            messages.WARNING,
        )

    def test_mark_confirmed(self):
        """Проверяем действие подтверждения заказа."""

        request = self._request(self.buyer)
        queryset = Order.objects.none()

        with patch.object(
            self.order_admin,
            '_bulk_set_state',
        ) as mocked:

            self.order_admin.mark_confirmed(
                request,
                queryset,
            )

        mocked.assert_called_once_with(
            request,
            queryset,
            'confirmed',
            'Подтверждён',
        )

    def test_mark_assembled(self):
        """Проверяем действие сборки заказа."""

        request = self._request(self.buyer)
        queryset = Order.objects.none()

        with patch.object(
            self.order_admin,
            '_bulk_set_state',
        ) as mocked:

            self.order_admin.mark_assembled(
                request,
                queryset,
            )

        mocked.assert_called_once_with(
            request,
            queryset,
            'assembled',
            'Собран',
        )

    def test_mark_sent(self):
        """Проверяем действие отправки заказа."""

        request = self._request(self.buyer)
        queryset = Order.objects.none()

        with patch.object(
            self.order_admin,
            '_bulk_set_state',
        ) as mocked:

            self.order_admin.mark_sent(
                request,
                queryset,
            )

        mocked.assert_called_once_with(
            request,
            queryset,
            'sent',
            'Отправлен',
        )

    def test_mark_delivered(self):
        """Проверяем действие доставки заказа."""

        request = self._request(self.buyer)
        queryset = Order.objects.none()

        with patch.object(
            self.order_admin,
            '_bulk_set_state',
        ) as mocked:

            self.order_admin.mark_delivered(
                request,
                queryset,
            )

        mocked.assert_called_once_with(
            request,
            queryset,
            'delivered',
            'Доставлен',
        )

    def test_shop_cannot_mark_canceled(self):
        """Поставщик не может отменять общий заказ."""

        request = self._request(self.shop_user)
        queryset = Order.objects.none()

        with patch.object(
            self.order_admin,
            'message_user',
        ) as mocked_message:

            with patch.object(
                self.order_admin,
                '_bulk_set_state',
            ) as mocked_bulk:

                self.order_admin.mark_canceled(
                    request,
                    queryset,
                )

        mocked_bulk.assert_not_called()

        mocked_message.assert_called_once_with(
            request,
            'Поставщик не может отменять общий заказ.',
            messages.ERROR,
        )

    def test_superuser_can_mark_canceled(self):
        """Суперпользователь может отменять заказы."""

        admin_user = User.objects.create_superuser(
            email='admin2@test.ru',
            password='x',
            username='admin2',
        )

        request = self._request(admin_user)
        queryset = Order.objects.none()

        with patch.object(
            self.order_admin,
            '_bulk_set_state',
        ) as mocked:

            self.order_admin.mark_canceled(
                request,
                queryset,
            )

        mocked.assert_called_once_with(
            request,
            queryset,
            'canceled',
            'Отменён',
        )
