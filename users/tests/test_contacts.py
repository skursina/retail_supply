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