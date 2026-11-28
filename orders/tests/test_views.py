
from unittest.mock import patch

from rest_framework.authtoken.models import Token
from rest_framework.test import APITestCase

from users.models import User, Shop, Contact
from products.models import Category, Product, ProductInfo
from orders.models import Order
from orders.services.exceptions import CartError
from orders.services.status import OrderStatusError


class OrderViewsTestCase(APITestCase):

    def setUp(self):
        self.buyer = User.objects.create_user(
            email='buyer_views@test.ru',
            password='Test123!',
            type='buyer',
            is_active=True,
            username='buyer_views',
        )

        self.shop_user = User.objects.create_user(
            email='shop_views@test.ru',
            password='Test123!',
            type='shop',
            is_active=True,
            username='shop_views',
        )

        self.shop = Shop.objects.create(
            name='Test Shop',
            user=self.shop_user,
        )

        category = Category.objects.create(name='Phones')
        category.shops.add(self.shop)

        product = Product.objects.create(
            name='Test Phone',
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

        self.address = Contact.objects.create(
            user=self.buyer,
            type='address',
            city='Moscow',
            street='Lenina',
            house='1',
            phone='+79990000000',
        )

        self.buyer_token = Token.objects.create(
            user=self.buyer
        ).key

        self.shop_token = Token.objects.create(
            user=self.shop_user
        ).key

    def authenticate_buyer(self):
        self.client.credentials(
            HTTP_AUTHORIZATION=f'Token {self.buyer_token}'
        )

    def authenticate_shop(self):
        self.client.credentials(
            HTTP_AUTHORIZATION=f'Token {self.shop_token}'
        )

    def authenticate_admin(self):
        admin = User.objects.create_user(
            email='admin_views@test.ru',
            password='Admin123!',
            type='buyer',
            is_active=True,
            is_staff=True,
            is_superuser=True,
            username='admin_views',
        )

        token = Token.objects.create(user=admin)

        self.client.credentials(
            HTTP_AUTHORIZATION=f'Token {token.key}'
        )

    def create_order(self):
        self.authenticate_buyer()

        response = self.client.post(
            '/api/cart/',
            {
                'product_info': self.info.id,
                'quantity': 2,
            },
        )

        self.assertEqual(response.status_code, 201)

        response = self.client.post(
            '/api/order/confirm/',
            {'contact': self.address.id},
        )

        self.assertEqual(response.status_code, 201)

        return response.data['order_id']

    # -------------------------
    # CART VIEW
    # -------------------------

    def test_cart_get_creates_and_returns_basket(self):
        self.authenticate_buyer()

        response = self.client.get('/api/cart/')

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['state'], 'basket')
        self.assertEqual(response.data['items'], [])

    def test_cart_post_for_shop_is_forbidden(self):
        self.authenticate_shop()

        response = self.client.post(
            '/api/cart/',
            {
                'product_info': self.info.id,
                'quantity': 1,
            },
        )

        self.assertEqual(response.status_code, 403)

    def test_cart_post_without_product_info(self):
        self.authenticate_buyer()

        response = self.client.post(
            '/api/cart/',
            {'quantity': 1},
        )

        self.assertEqual(response.status_code, 400)

    def test_cart_post_service_error(self):
        self.authenticate_buyer()

        with patch(
            'orders.views.add_to_cart',
            side_effect=CartError('Ошибка корзины'),
        ):
            response = self.client.post(
                '/api/cart/',
                {
                    'product_info': self.info.id,
                    'quantity': 1,
                },
            )

        self.assertEqual(response.status_code, 400)

    # -------------------------
    # CART ITEM VIEW
    # -------------------------

    def test_cart_item_update_success(self):
        self.authenticate_buyer()

        response = self.client.post(
            '/api/cart/',
            {
                'product_info': self.info.id,
                'quantity': 1,
            },
        )

        item_id = response.data['item_id']

        response = self.client.put(
            f'/api/cart/items/{item_id}/',
            {'quantity': 3},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['quantity'], 3)

    def test_cart_item_update_error(self):
        self.authenticate_buyer()

        with patch(
            'orders.views.update_cart_item',
            side_effect=CartError('Ошибка изменения'),
        ):
            response = self.client.put(
                '/api/cart/items/999999/',
                {'quantity': 3},
            )

        self.assertEqual(response.status_code, 400)

    def test_cart_item_delete_success(self):
        self.authenticate_buyer()

        response = self.client.post(
            '/api/cart/',
            {
                'product_info': self.info.id,
                'quantity': 1,
            },
        )

        item_id = response.data['item_id']

        response = self.client.delete(
            f'/api/cart/items/{item_id}/'
        )

        self.assertEqual(response.status_code, 204)

    def test_cart_item_delete_error(self):
        self.authenticate_buyer()

        with patch(
            'orders.views.remove_cart_item',
            side_effect=CartError('Позиция не найдена'),
        ):
            response = self.client.delete(
                '/api/cart/items/999999/'
            )

        self.assertEqual(response.status_code, 404)

    # -------------------------
    # ORDER CONFIRM
    # -------------------------

    def test_confirm_order_for_shop_forbidden(self):
        self.authenticate_shop()

        response = self.client.post(
            '/api/order/confirm/',
            {'contact': self.address.id},
        )

        self.assertEqual(response.status_code, 403)

    def test_confirm_order_without_contact(self):
        self.authenticate_buyer()

        response = self.client.post(
            '/api/order/confirm/',
            {},
        )

        self.assertEqual(response.status_code, 400)

    def test_confirm_order_service_error(self):
        self.authenticate_buyer()

        self.client.post(
            '/api/cart/',
            {
                'product_info': self.info.id,
                'quantity': 1,
            },
        )

        response = self.client.post(
            '/api/order/confirm/',
            {'contact': 999999},
        )

        self.assertEqual(response.status_code, 400)

    # -------------------------
    # ORDER LIST
    # -------------------------

    def test_admin_sees_orders_but_not_baskets(self):
        self.create_order()

        another_buyer = User.objects.create_user(
            email='another_views@test.ru',
            password='Test123!',
            type='buyer',
            is_active=True,
            username='another_views',
        )

        Order.objects.create(
            user=another_buyer,
            state='basket',
        )

        self.authenticate_admin()

        response = self.client.get('/api/orders/')

        self.assertEqual(response.status_code, 200)

        orders = response.data['results']

        self.assertEqual(len(orders), 1)
        self.assertNotEqual(orders[0]['state'], 'basket')

    def test_buyer_sees_only_own_orders_and_not_baskets(self):
        """Покупатель видит только свои заказы, кроме корзин."""

        own_order_id = self.create_order()

        # Создаём чужой оформленный заказ.
        another_buyer = User.objects.create_user(
            email='foreign_buyer@test.ru',
            password='Test123!',
            type='buyer',
            is_active=True,
            username='foreign_buyer',
        )

        foreign_order = Order.objects.create(
            user=another_buyer,
            state='new',
        )

        # Создаём собственную корзину после оформления заказа.
        basket = Order.objects.create(
            user=self.buyer,
            state='basket',
        )

        self.authenticate_buyer()

        response = self.client.get('/api/orders/')

        self.assertEqual(response.status_code, 200)

        orders = response.data['results']
        order_ids = [item['id'] for item in orders]

        self.assertIn(own_order_id, order_ids)
        self.assertNotIn(foreign_order.pk, order_ids)
        self.assertNotIn(basket.pk, order_ids)

    def test_shop_without_shop_sees_empty_list(self):
        shop_user = User.objects.create_user(
            email='no_shop@test.ru',
            password='Test123!',
            type='shop',
            is_active=True,
            username='no_shop',
        )

        token = Token.objects.create(user=shop_user)

        self.client.credentials(
            HTTP_AUTHORIZATION=f'Token {token.key}'
        )

        response = self.client.get('/api/orders/')

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['results'], [])

    # -------------------------
    # ORDER DETAIL
    # -------------------------

    def test_admin_can_view_order(self):
        order_id = self.create_order()

        self.authenticate_admin()

        response = self.client.get(
            f'/api/orders/{order_id}/'
        )

        self.assertEqual(response.status_code, 200)

    def test_shop_without_shop_cannot_view_order(self):
        order_id = self.create_order()

        shop_user = User.objects.create_user(
            email='no_shop_detail@test.ru',
            password='Test123!',
            type='shop',
            is_active=True,
            username='no_shop_detail',
        )

        token = Token.objects.create(user=shop_user)

        self.client.credentials(
            HTTP_AUTHORIZATION=f'Token {token.key}'
        )

        response = self.client.get(
            f'/api/orders/{order_id}/'
        )

        self.assertEqual(response.status_code, 404)

    # -------------------------
    # ORDER STATUS
    # -------------------------

    def test_shop_without_shop_cannot_change_status(self):
        shop_user = User.objects.create_user(
            email='no_shop_status@test.ru',
            password='Test123!',
            type='shop',
            is_active=True,
            username='no_shop_status',
        )

        token = Token.objects.create(user=shop_user)

        self.client.credentials(
            HTTP_AUTHORIZATION=f'Token {token.key}'
        )

        response = self.client.put(
            '/api/orders/999999/status/',
            {'state': 'confirmed'},
            format='json',
        )

        self.assertEqual(response.status_code, 403)

    def test_shop_cannot_change_foreign_order_status(self):
        order_id = self.create_order()

        other_shop_user = User.objects.create_user(
            email='foreign_shop@test.ru',
            password='Test123!',
            type='shop',
            is_active=True,
            username='foreign_shop',
        )

        Shop.objects.create(
            name='Foreign Shop',
            user=other_shop_user,
        )

        token = Token.objects.create(user=other_shop_user)

        self.client.credentials(
            HTTP_AUTHORIZATION=f'Token {token.key}'
        )

        response = self.client.put(
            f'/api/orders/{order_id}/status/',
            {'state': 'confirmed'},
            format='json',
        )

        self.assertEqual(response.status_code, 404)

    def test_status_service_error_returns_400(self):
        order_id = self.create_order()

        self.authenticate_admin()

        with patch(
            'orders.views.change_order_status',
            side_effect=OrderStatusError('Недопустимый переход'),
        ):
            response = self.client.put(
                f'/api/orders/{order_id}/status/',
                {'state': 'confirmed'},
                format='json',
            )

        self.assertEqual(response.status_code, 400)

    def test_order_string_representation(self):
        """Проверяем строковое представление заказа."""

        order_id = self.create_order()
        order = Order.objects.get(pk=order_id)

        expected = (
            f'Заказ №{order.pk} от '
            f'{order.dt:%Y-%m-%d %H:%M}'
        )

        self.assertEqual(str(order), expected)

    def test_order_item_string_representation(self):
        """Проверяем строковое представление позиции заказа."""

        order_id = self.create_order()

        order = Order.objects.get(pk=order_id)
        item = order.ordered_items.first()

        self.assertEqual(
            str(item),
            f'{item.product_info.product.name} × {item.quantity}',
        )

    def test_staff_without_superuser_can_change_order_status(self):
        """Обычный сотрудник может изменить статус заказа."""

        order_id = self.create_order()

        staff = User.objects.create_user(
            email='staff_views@test.ru',
            password='Staff123!',
            type='buyer',
            is_active=True,
            is_staff=True,
            is_superuser=False,
            username='staff_views',
        )

        token = Token.objects.create(user=staff)

        self.client.credentials(
            HTTP_AUTHORIZATION=f'Token {token.key}'
        )

        response = self.client.put(
            f'/api/orders/{order_id}/status/',
            {'state': 'confirmed'},
            format='json',
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['Status'], True)
        self.assertEqual(response.data['state'], 'confirmed')