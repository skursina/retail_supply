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

YAML_DUP = YAML_OK.replace(b'id: 2', b'id: 1')
YAML_BROKEN = b"shop: 'X'\nthis is not yaml: ["


class ImporterTestCase(TestCase):

    def setUp(self):
        self.user = User.objects.create_user(
            email='shop@test.ru', password='x', type='shop',
            is_active=True, username='shop',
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
            email='shop2@test.ru', password='x', type='shop',
            is_active=True, username='shop2',
        )
        stats = import_from_yaml_stream(user2, YAML_OK)
        self.assertEqual(stats.products_created, 0)
        self.assertEqual(stats.products_reused, 2)
        self.assertEqual(ProductInfo.objects.count(), 4)

    def test_stale_offers_deactivated_not_deleted(self):
        import_from_yaml_stream(self.user, YAML_OK)
        # Обрезаем прайс: оставляем только товар id=1
        short_yaml = YAML_OK.split(b'  - id: 2')[0]
        import_from_yaml_stream(self.user, short_yaml)
        stale = ProductInfo.objects.filter(external_id=2).first()
        self.assertIsNotNone(stale)   # не удалён
        self.assertEqual(stale.quantity, 0)

    
    def test_empty_goods_deactivates_all_offers(self):
        """Пустой прайс снимает весь ассортимент с продажи."""

        import_from_yaml_stream(self.user, YAML_OK)

        empty_yaml = b"""
shop: "Test Shop"
categories: []
goods: []
"""

        stats = import_from_yaml_stream(
            self.user,
            empty_yaml,
        )

        self.assertEqual(stats.product_infos_deactivated, 2)

        self.assertEqual(
            ProductInfo.objects.filter(
                shop__user=self.user,
                quantity=0,
            ).count(),
            2,
        )

        # Записи не удаляются
        self.assertEqual(
            ProductInfo.objects.filter(
                shop__user=self.user,
            ).count(),
            2,
        )

    def test_boolean_price_is_rejected(self):
        """True не должен приниматься вместо числовой цены."""

        invalid_yaml = YAML_OK.replace(
            b'price: 100',
            b'price: true',
        )

        with self.assertRaises(ImportValidationError):
            import_from_yaml_stream(
                self.user,
                invalid_yaml,
            )

    def test_invalid_last_product_rolls_back_import(self):
        """Ошибка последнего товара откатывает весь импорт."""

        import_from_yaml_stream(self.user, YAML_OK)

        products_before = Product.objects.count()
        infos_before = ProductInfo.objects.count()

        invalid_yaml = YAML_OK.replace(
            b'price: 110',
            b'price: -110',
        )

        with self.assertRaises(ImportValidationError):
            import_from_yaml_stream(
                self.user,
                invalid_yaml,
            )

        self.assertEqual(
            Product.objects.count(),
            products_before,
        )

        self.assertEqual(
            ProductInfo.objects.count(),
            infos_before,
        )
