from rest_framework.authtoken.models import Token
from rest_framework.test import APITestCase

from users.models import User


class ContactLimitsTestCase(APITestCase):

    def setUp(self):
        self.user = User.objects.create_user(
            email='b@t.ru', password='x', type='buyer',
            is_active=True, username='b',
        )
        token, _ = Token.objects.get_or_create(user=self.user)
        self.client.credentials(HTTP_AUTHORIZATION=f'Token {token.key}')

    def test_only_one_phone(self):
        r1 = self.client.post('/api/contacts/', {'type': 'phone', 'phone': '+79990001122'})
        self.assertEqual(r1.status_code, 201)
        r2 = self.client.post('/api/contacts/', {'type': 'phone', 'phone': '+79990003344'})
        self.assertEqual(r2.status_code, 400)

    def test_max_five_addresses(self):
        for i in range(5):
            r = self.client.post('/api/contacts/', {
                'type': 'address', 'city': 'M', 'street': 'L',
                'house': str(i), 'phone': '+7999',
            })
            self.assertEqual(r.status_code, 201, msg=f'attempt {i+1}: {r.data}')
        r = self.client.post('/api/contacts/', {
            'type': 'address', 'city': 'M', 'street': 'L',
            'house': '999', 'phone': '+7999',
        })
        self.assertEqual(r.status_code, 400)

    def test_cannot_access_foreign_contact(self):
        other = User.objects.create_user(
            email='o@t.ru', password='x', type='buyer',
            is_active=True, username='o',
        )
        foreign = other.contacts.create(
            type='address', city='M', street='L', house='1', phone='+7999',
        )
        r = self.client.get(f'/api/contacts/{foreign.pk}/')
        self.assertEqual(r.status_code, 404)

    def test_contacts_list_is_not_paginated(self):
        """Fix D.1: /api/contacts/ должен возвращать массив."""
        self.client.post('/api/contacts/', {
            'type': 'address', 'city': 'M', 'street': 'L', 'house': '1', 'phone': '+7999',
        })
        r = self.client.get('/api/contacts/')
        self.assertEqual(r.status_code, 200)
        self.assertIsInstance(r.data, list)

    def test_phone_without_number_is_rejected(self):
        """Телефон обязателен для телефонного контакта."""

        from rest_framework.exceptions import ValidationError
        from users.serializers import ContactSerializer

        serializer = ContactSerializer()

        with self.assertRaises(ValidationError):
            serializer.validate({
                'type': 'phone',
            })

    def test_address_without_required_fields_is_rejected(self):
        """Проверяем обязательные поля адреса."""

        from rest_framework.exceptions import ValidationError
        from users.serializers import ContactSerializer

        serializer = ContactSerializer()

        with self.assertRaises(ValidationError):
            serializer.validate({
                'type': 'address',
                'city': 'Москва',
            })

    def test_unknown_contact_type_is_rejected(self):
        """Неизвестный тип контакта отклоняется."""

        from rest_framework.exceptions import ValidationError
        from users.serializers import ContactSerializer

        serializer = ContactSerializer()

        with self.assertRaises(ValidationError):
            serializer.validate({
                'type': 'unknown',
            })
    def test_phone_update_skips_creation_limit(self):
        """Обновление существующего телефона не проверяет лимит создания."""

        from users.serializers import ContactSerializer

        contact = self.user.contacts.create(
            type='phone',
            phone='+79990001122',
        )

        serializer = ContactSerializer(instance=contact)

        result = serializer.validate({'type': 'phone'})

        self.assertEqual(result['type'], 'phone')

    def test_phone_creation_without_request_context(self):
        """Создание телефона без request не вызывает проверку лимита."""

        from users.serializers import ContactSerializer

        serializer = ContactSerializer(context={})

        result = serializer.validate({
            'type': 'phone',
            'phone': '+79990001122',
        })

        self.assertEqual(result['phone'], '+79990001122')

    def test_address_update_skips_creation_limit(self):
        """Обновление существующего адреса не проверяет лимит создания."""

        from users.serializers import ContactSerializer

        contact = self.user.contacts.create(
            type='address',
            city='Москва',
            street='Ленина',
            house='1',
            phone='+79990001122',
        )

        serializer = ContactSerializer(instance=contact)

        result = serializer.validate({'type': 'address'})

        self.assertEqual(result['type'], 'address')

    def test_address_creation_without_request_context(self):
        """Создание адреса без request не вызывает проверку лимита."""

        from users.serializers import ContactSerializer

        serializer = ContactSerializer(context={})

        result = serializer.validate({
            'type': 'address',
            'city': 'Москва',
            'street': 'Ленина',
            'house': '1',
            'phone': '+79990001122',
        })

        self.assertEqual(result['city'], 'Москва')