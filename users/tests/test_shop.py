from rest_framework.authtoken.models import Token
from rest_framework.test import APITestCase

from users.models import User, Shop


class ShopProfileTestCase(APITestCase):

    def setUp(self):
        self.shop_user = User.objects.create_user(
            email='s@t.ru', password='x', type='shop',
            is_active=True, username='s',
        )
        self.shop = Shop.objects.create(name='S1', user=self.shop_user)
        token, _ = Token.objects.get_or_create(user=self.shop_user)
        self.client.credentials(HTTP_AUTHORIZATION=f'Token {token.key}')

    def test_shop_profile_returns_own_shop(self):
        response = self.client.get('/api/shop/')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['name'], 'S1')
        self.assertTrue(response.data['state'])

    def test_buyer_cannot_see_shop_profile(self):
        buyer = User.objects.create_user(
            email='b@t.ru', password='x', type='buyer',
            is_active=True, username='b',
        )
        token, _ = Token.objects.get_or_create(user=buyer)
        self.client.credentials(HTTP_AUTHORIZATION=f'Token {token.key}')
        response = self.client.get('/api/shop/')
        self.assertEqual(response.status_code, 403)

    def test_shop_profile_without_shop_returns_404(self):
        """Поставщик без магазина получает 404."""

        user = User.objects.create_user(
            email='orphan_profile@test.ru',
            password='Qwerty123!',
            type='shop',
            is_active=True,
            username='orphan_profile',
        )

        token = Token.objects.create(user=user)

        self.client.credentials(
            HTTP_AUTHORIZATION=f'Token {token.key}'
        )

        response = self.client.get('/api/shop/')

        self.assertEqual(response.status_code, 404)
        self.assertEqual(
            response.data['Error'],
            'Магазин не найден.',
        )

class ShopStateTestCase(APITestCase):

    def setUp(self):
        self.shop_user = User.objects.create_user(
            email='s@t.ru', password='x', type='shop',
            is_active=True, username='s',
        )
        self.shop = Shop.objects.create(name='S1', user=self.shop_user)
        token, _ = Token.objects.get_or_create(user=self.shop_user)
        self.client.credentials(HTTP_AUTHORIZATION=f'Token {token.key}')

    def test_shop_can_disable_orders(self):
        response = self.client.put('/api/shop/state/', {'state': False}, format='json')
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.data['state'])
        self.assertTrue(response.data['changed'])
        self.shop.refresh_from_db()
        self.assertFalse(self.shop.state)

    def test_shop_can_enable_orders(self):
        self.shop.state = False
        self.shop.save()
        response = self.client.put('/api/shop/state/', {'state': True}, format='json')
        self.assertEqual(response.status_code, 200)
        self.shop.refresh_from_db()
        self.assertTrue(self.shop.state)

    def test_idempotent_when_state_unchanged(self):
        response = self.client.put('/api/shop/state/', {'state': True}, format='json')
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.data['changed'])

    def test_non_bool_state_rejected(self):
        response = self.client.put('/api/shop/state/', {'state': 'yes'}, format='json')
        self.assertEqual(response.status_code, 400)

    def test_buyer_forbidden(self):
        buyer = User.objects.create_user(
            email='b@t.ru', password='x', type='buyer',
            is_active=True, username='b',
        )
        token, _ = Token.objects.get_or_create(user=buyer)
        self.client.credentials(HTTP_AUTHORIZATION=f'Token {token.key}')
        response = self.client.put('/api/shop/state/', {'state': False}, format='json')
        self.assertEqual(response.status_code, 403)

    def test_shop_without_shop_object_returns_404(self):
        no_shop_user = User.objects.create_user(
            email='orphan@t.ru', password='x', type='shop',
            is_active=True, username='orphan',
        )
        token, _ = Token.objects.get_or_create(user=no_shop_user)
        self.client.credentials(HTTP_AUTHORIZATION=f'Token {token.key}')
        response = self.client.put('/api/shop/state/', {'state': False}, format='json')
        self.assertEqual(response.status_code, 404)

    def test_disabled_shop_blocks_cart(self):
        """Ключевой интеграционный тест: state=false → нельзя добавить в корзину."""
        from products.models import Category, Product, ProductInfo

        cat = Category.objects.create(name='C1')
        cat.shops.add(self.shop)
        prod = Product.objects.create(name='P', category=cat)
        info = ProductInfo.objects.create(
            product=prod, shop=self.shop, external_id=1,
            quantity=10, price=100, price_rrc=120,
        )

        buyer = User.objects.create_user(
            email='b@t.ru', password='x', type='buyer',
            is_active=True, username='b',
        )
        buyer_token, _ = Token.objects.get_or_create(user=buyer)
        self.client.credentials(HTTP_AUTHORIZATION=f'Token {buyer_token.key}')

        # Пока shop открыт — добавление работает
        r = self.client.post('/api/cart/', {'product_info': info.id, 'quantity': 1})
        self.assertEqual(r.status_code, 201)

        # Закрываем магазин
        self.shop.state = False
        self.shop.save()

        # Новая попытка добавить — должна упасть
        r = self.client.post('/api/cart/', {'product_info': info.id, 'quantity': 1})
        self.assertEqual(r.status_code, 400)
        self.assertIn('не принимает', r.data['Error'])