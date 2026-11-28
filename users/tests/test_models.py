
from django.test import TestCase

from users.models import (
    User,
    Shop,
    Contact,
    ConfirmEmailToken,
)


class UserManagerTestCase(TestCase):

    def test_create_user_without_email_raises_error(self):
        with self.assertRaisesMessage(
            ValueError,
            'Email обязателен',
        ):
            User.objects.create_user(
                email='',
                password='test123',
            )

    def test_create_superuser_without_staff_raises_error(self):
        with self.assertRaisesMessage(
            ValueError,
            'Superuser must have is_staff=True.',
        ):
            User.objects.create_superuser(
                email='admin1@test.ru',
                password='test123',
                is_staff=False,
            )

    def test_create_superuser_without_superuser_flag_raises_error(self):
        with self.assertRaisesMessage(
            ValueError,
            'Superuser must have is_superuser=True.',
        ):
            User.objects.create_superuser(
                email='admin2@test.ru',
                password='test123',
                is_superuser=False,
            )

    
    def test_create_superuser_success(self):
        admin = User.objects.create_superuser(
            email='admin@test.ru',
            password='test123',
        )

        self.assertTrue(admin.is_staff)
        self.assertTrue(admin.is_superuser)
        self.assertTrue(admin.is_active)


class UserModelsStringTestCase(TestCase):

    def setUp(self):
        self.user = User.objects.create_user(
            email='models@test.ru',
            password='test123',
            first_name='Ivan',
            last_name='Ivanov',
            is_active=True,
        )

    def test_user_str_with_name(self):
        self.assertEqual(
            str(self.user),
            'Ivan Ivanov',
        )

    def test_user_str_without_name(self):
        self.user.first_name = ''
        self.user.last_name = ''

        self.assertEqual(
            str(self.user),
            'models@test.ru',
        )

    def test_shop_str(self):
        shop = Shop.objects.create(
            name='Test Shop',
            user=self.user,
        )

        self.assertEqual(
            str(shop),
            'Test Shop',
        )

    def test_contact_phone_str(self):
        contact = Contact.objects.create(
            user=self.user,
            type='phone',
            phone='+79991234567',
        )

        self.assertEqual(
            str(contact),
            'Телефон: +79991234567',
        )

    def test_contact_address_str(self):
        contact = Contact.objects.create(
            user=self.user,
            type='address',
            city='Москва',
            street='Ленина',
            house='10',
        )

        self.assertEqual(
            str(contact),
            'Москва Ленина 10',
        )

    def test_confirm_email_token_str(self):
        token = ConfirmEmailToken.objects.create(
            user=self.user,
            key='test-confirm-token',
        )

        self.assertEqual(
            str(token),
            f'Confirm email token for {self.user}',
        )

    
    def test_generate_confirm_email_key(self):
        key = ConfirmEmailToken.generate_key()

        self.assertTrue(key)
        self.assertIsInstance(key, str)

    
    def test_confirm_email_token_generates_key_on_save(self):
        token = ConfirmEmailToken.objects.create(
            user=self.user,
        )

        self.assertTrue(token.key)
        self.assertIsInstance(token.key, str)

        token.refresh_from_db()

        self.assertTrue(token.key)
