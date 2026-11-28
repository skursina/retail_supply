
from rest_framework.authtoken.models import Token
from rest_framework.test import APITestCase

from users.models import User, Shop, Contact
from products.models import Category, Product, ProductInfo
from orders.models import Order


class OrdersAccessTestCase(APITestCase):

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
        cat = Category.objects.create(name='C1'); cat.shops.add(self.shop)
        prod = Product.objects.create(name='P', category=cat)
        self.info = ProductInfo.objects.create(
            product=prod, shop=self.shop, external_id=1,
            quantity=10, price=100, price_rrc=120,
        )
        self.buyer_token = Token.objects.create(user=self.buyer).key
        self.shop_token = Token.objects.create(user=self.shop_user).key
        self.address = Contact.objects.create(
            user=self.buyer, type='address',
            city='M', street='L', house='1', phone='+7999',
        )

    def _buyer(self):
        self.client.credentials(HTTP_AUTHORIZATION=f'Token {self.buyer_token}')

    def _shop(self):
        self.client.credentials(HTTP_AUTHORIZATION=f'Token {self.shop_token}')

    def test_full_flow(self):
        # добавить в корзину
        self._buyer()
        r = self.client.post('/api/cart/', {'product_info': self.info.id, 'quantity': 2})
        self.assertEqual(r.status_code, 201)

        # подтвердить
        r = self.client.post('/api/order/confirm/', {'contact': self.address.id})
        self.assertEqual(r.status_code, 201)
        order_id = r.data['order_id']

        # покупатель видит свой заказ
        r = self.client.get(f'/api/orders/{order_id}/')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data['state'], 'new')

        # поставщик видит тот же заказ
        self._shop()
        r = self.client.get(f'/api/orders/{order_id}/')
        self.assertEqual(r.status_code, 200)

    def test_shop_cannot_see_foreign_orders(self):
        # заказ от другого магазина
        other_shop_user = User.objects.create_user(
            email='s2@t.ru', password='x', type='shop',
            is_active=True, username='s2',
        )
        other_shop = Shop.objects.create(name='S2', user=other_shop_user)
        cat = Category.objects.create(name='C2'); cat.shops.add(other_shop)
        prod = Product.objects.create(name='P2', category=cat)
        other_info = ProductInfo.objects.create(
            product=prod, shop=other_shop, external_id=1,
            quantity=10, price=100, price_rrc=120,
        )
        self._buyer()
        self.client.post('/api/cart/', {'product_info': other_info.id, 'quantity': 1})
        r = self.client.post('/api/order/confirm/', {'contact': self.address.id})
        order_id = r.data['order_id']

        self._shop()
        r = self.client.get(f'/api/orders/{order_id}/')
        self.assertEqual(r.status_code, 404)

    def test_shop_cannot_see_basket(self):
        """Ключевой кейс: поставщик не должен видеть корзины."""
        self._buyer()
        self.client.post('/api/cart/', {'product_info': self.info.id, 'quantity': 1})
        basket = Order.objects.get(user=self.buyer, state='basket')

        self._shop()
        r = self.client.get(f'/api/orders/{basket.id}/')
        self.assertEqual(r.status_code, 404)

    def test_shop_can_change_status(self):
        self._buyer()
        self.client.post('/api/cart/', {'product_info': self.info.id, 'quantity': 1})
        r = self.client.post('/api/order/confirm/', {'contact': self.address.id})
        order_id = r.data['order_id']

        self._shop()
        r = self.client.put(f'/api/orders/{order_id}/status/', {'state': 'confirmed'})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data['state'], 'confirmed')

    def test_buyer_cannot_change_status(self):
        self._buyer()
        self.client.post('/api/cart/', {'product_info': self.info.id, 'quantity': 1})
        r = self.client.post('/api/order/confirm/', {'contact': self.address.id})
        order_id = r.data['order_id']

        r = self.client.put(f'/api/orders/{order_id}/status/', {'state': 'confirmed'})
        self.assertEqual(r.status_code, 403)

    def _create_order(self, quantity=2):
        self._buyer()

        response = self.client.post(
            '/api/cart/',
            {
                'product_info': self.info.id,
                'quantity': quantity,
            },
        )
        self.assertEqual(response.status_code, 201)

        response = self.client.post(
            '/api/order/confirm/',
            {'contact': self.address.id},
        )
        self.assertEqual(response.status_code, 201)

        return response.data['order_id']

    
    def test_shop_cannot_cancel_common_order(self):
        """Поставщик не может отменить общий заказ."""

        order_id = self._create_order(quantity=2)

        self._shop()

        response = self.client.put(
            f'/api/orders/{order_id}/status/',
            {'state': 'canceled'},
            format='json',
        )

        self.assertEqual(response.status_code, 403)

        order = Order.objects.get(pk=order_id)
        self.info.refresh_from_db()

        self.assertEqual(order.state, 'new')
        self.assertEqual(self.info.quantity, 8)

    def test_admin_can_cancel_order_and_restore_stock(self):
        """Администратор отменяет заказ и возвращает остатки."""

        order_id = self._create_order(quantity=2)

        admin_user = User.objects.create_user(
            email='admin@test.ru',
            password='AdminPass123!',
            type='buyer',
            is_active=True,
            is_staff=True,
            is_superuser=True,
            username='admin',
        )

        admin_token = Token.objects.create(
            user=admin_user,
        )

        self.client.credentials(
            HTTP_AUTHORIZATION=f'Token {admin_token.key}'
        )

        response = self.client.put(
            f'/api/orders/{order_id}/status/',
            {'state': 'canceled'},
            format='json',
        )

        self.assertEqual(response.status_code, 200)

        order = Order.objects.get(pk=order_id)
        self.info.refresh_from_db()

        self.assertEqual(order.state, 'canceled')
        self.assertEqual(self.info.quantity, 10)
        self.assertTrue(response.data['changed'])

    def test_repeated_api_cancel_does_not_restore_stock_twice(self):
        """Повторный API-запрос не увеличивает остатки повторно."""

        order_id = self._create_order(quantity=2)

        admin_user = User.objects.create_user(
            email='admin2@test.ru',
            password='AdminPass123!',
            type='buyer',
            is_active=True,
            is_staff=True,
            is_superuser=True,
            username='admin2',
        )

        admin_token = Token.objects.create(
            user=admin_user,
        )

        self.client.credentials(
            HTTP_AUTHORIZATION=f'Token {admin_token.key}'
        )

        url = f'/api/orders/{order_id}/status/'
        data = {'state': 'canceled'}

        first_response = self.client.put(
            url, data, format='json',
        )
        self.assertEqual(first_response.status_code, 200)

        second_response = self.client.put(
            url, data, format='json',
        )
        self.assertEqual(second_response.status_code, 200)

        self.info.refresh_from_db()

        self.assertEqual(self.info.quantity, 10)
        self.assertFalse(second_response.data['changed'])


    def test_shop_sees_only_its_items_in_mixed_order(self):
        """Поставщик видит только собственные позиции общего заказа."""

        other_shop_user = User.objects.create_user(
            email='other_shop@test.ru',
            password='x',
            type='shop',
            is_active=True,
            username='other_shop',
        )

        other_shop = Shop.objects.create(
            name='Other Shop',
            user=other_shop_user,
        )

        other_category = Category.objects.create(name='Other Category')
        other_category.shops.add(other_shop)

        other_product = Product.objects.create(
            name='Other Product',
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

        # Создаём общий заказ с товарами двух магазинов.
        self._buyer()

        self.client.post(
            '/api/cart/',
            {'product_info': self.info.id, 'quantity': 1},
        )

        self.client.post(
            '/api/cart/',
            {'product_info': other_info.id, 'quantity': 1},
        )

        response = self.client.post(
            '/api/order/confirm/',
            {'contact': self.address.id},
        )

        self.assertEqual(response.status_code, 201)

        order_id = response.data['order_id']

        # Авторизуемся как первый поставщик.
        self._shop()

        response = self.client.get(
            f'/api/orders/{order_id}/'
        )

        self.assertEqual(response.status_code, 200)

        # Проверяем, что поставщик видит только собственный товар.
        visible_items = response.data['items']

        self.assertEqual(len(visible_items), 1)

        self.assertEqual(
            visible_items[0]['product_info'],
            self.info.id,
        )

        # Проверяем сумму только собственных позиций.
        self.assertEqual(response.data['total_sum'], 100)


    def _create_mixed_order(self):
        """Создаёт заказ с товарами двух разных магазинов."""

        other_shop_user = User.objects.create_user(
            email='other_shop@test.ru',
            password='x',
            type='shop',
            is_active=True,
            username='other_shop',
        )

        other_shop = Shop.objects.create(
            name='Other Shop',
            user=other_shop_user,
        )

        category = Category.objects.create(
            name='Other Category',
        )
        category.shops.add(other_shop)

        product = Product.objects.create(
            name='Other Product',
            category=category,
        )

        other_info = ProductInfo.objects.create(
            product=product,
            shop=other_shop,
            external_id=2,
            quantity=10,
            price=200,
            price_rrc=220,
        )

        self._buyer()

        response = self.client.post(
            '/api/cart/',
            {'product_info': self.info.id, 'quantity': 1},
        )
        self.assertEqual(response.status_code, 201)

        response = self.client.post(
            '/api/cart/',
            {'product_info': other_info.id, 'quantity': 1},
        )
        self.assertEqual(response.status_code, 201)

        response = self.client.post(
            '/api/order/confirm/',
            {'contact': self.address.id},
        )
        self.assertEqual(response.status_code, 201)

        return response.data['order_id'], other_info, other_shop_user

    def test_second_shop_sees_only_its_items(self):
        """Второй поставщик видит только собственные товары."""

        order_id, other_info, other_shop_user = (
            self._create_mixed_order()
        )

        token = Token.objects.create(
            user=other_shop_user,
        )

        self.client.credentials(
            HTTP_AUTHORIZATION=f'Token {token.key}'
        )

        response = self.client.get(
            f'/api/orders/{order_id}/'
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data['items']), 1)

        self.assertEqual(
            response.data['items'][0]['product_info'],
            other_info.id,
        )

        self.assertEqual(
            response.data['total_sum'],
            200,
        )

    def test_buyer_sees_all_items_in_mixed_order(self):
        """Покупатель видит все позиции и полную сумму."""

        order_id, other_info, _ = self._create_mixed_order()

        self._buyer()

        response = self.client.get(
            f'/api/orders/{order_id}/'
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data['items']), 2)

        product_info_ids = {
            item['product_info']
            for item in response.data['items']
        }

        self.assertEqual(
            product_info_ids,
            {self.info.id, other_info.id},
        )

        self.assertEqual(
            response.data['total_sum'],
            300,
        )

    def test_admin_sees_all_items_in_mixed_order(self):
        """Администратор видит весь общий заказ."""

        order_id, other_info, _ = self._create_mixed_order()

        admin = User.objects.create_user(
            email='admin_mixed@test.ru',
            password='AdminPass123!',
            type='buyer',
            is_active=True,
            is_staff=True,
            is_superuser=True,
            username='admin_mixed',
        )

        token = Token.objects.create(user=admin)

        self.client.credentials(
            HTTP_AUTHORIZATION=f'Token {token.key}'
        )

        response = self.client.get(
            f'/api/orders/{order_id}/'
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data['items']), 2)
        self.assertEqual(response.data['total_sum'], 300)

    def test_shop_order_list_contains_only_its_items(self):
        """В списке заказов поставщик видит только свои позиции."""

        order_id, _, _ = self._create_mixed_order()

        self._shop()

        response = self.client.get('/api/orders/')

        self.assertEqual(response.status_code, 200)

        orders = response.data['results']

        mixed_order = next(
            item for item in orders
            if item['id'] == order_id
        )

        self.assertEqual(
            len(mixed_order['items']),
            1,
        )

        self.assertEqual(
            mixed_order['items'][0]['product_info'],
            self.info.id,
        )

        self.assertEqual(
            mixed_order['total_sum'],
            100,
        )
