from django.test import TestCase

from users.models import User, Shop
from products.models import Category, Product, ProductInfo, ProductParameter
from products.services.importer import import_from_yaml_stream
from products.services.exceptions import ImportValidationError

YAML_OK = b"""
shop: "Test Shop"
categories:
  - id: 1
    name: "Cat A"
goods:
  - id: 1
    category: 1
    name: "Phone"
    model: "P1"
    price: 100
    price_rrc: 120
    quantity: 5
    parameters:
      Color: "Black"
  - id: 2
    category: 1
    name: "Phone"
    model: "P1"
    price: 110
    price_rrc: 120
    quantity: 3
    parameters:
      Color: "White"
"""

YAML_DUP = YAML_OK.replace(b'id: 2', b'id: 1')  # дублирующийся external_id


class ImporterTestCase(TestCase):

    def setUp(self):
        self.user = User.objects.create_user(
            email='shop@test.ru', password='x', type='shop', is_active=True,
            username='shop',
        )

    def test_two_products_with_different_params(self):
        stats = import_from_yaml_stream(self.user, YAML_OK)
        self.assertEqual(stats.products_created, 2)
        self.assertEqual(Product.objects.count(), 2)
        self.assertEqual(ProductInfo.objects.count(), 2)

    def test_idempotent_reimport(self):
        import_from_yaml_stream(self.user, YAML_OK)
        stats = import_from_yaml_stream(self.user, YAML_OK)
        self.assertEqual(stats.products_created, 0)
        self.assertEqual(stats.product_infos_updated, 2)
        self.assertEqual(ProductInfo.objects.count(), 2)

    def test_duplicate_external_id_raises(self):
        with self.assertRaises(ImportValidationError):
            import_from_yaml_stream(self.user, YAML_DUP)

    def test_product_shared_between_shops(self):
        import_from_yaml_stream(self.user, YAML_OK)
        user2 = User.objects.create_user(
            email='shop2@test.ru', password='x', type='shop', is_active=True,
            username='shop2',
        )
        stats = import_from_yaml_stream(user2, YAML_OK)
        self.assertEqual(stats.products_created, 0)
        self.assertEqual(stats.products_reused, 2)
        self.assertEqual(ProductInfo.objects.count(), 4)