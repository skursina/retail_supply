from django.test import TestCase
from unittest.mock import patch
import yaml

from users.models import User, Shop
from products.models import (
    Category,
    Parameter,
    Product,
    ProductInfo,
    ProductParameter,
)
from products.services.importer import (
    import_from_yaml_stream, 
    validate_good,
    validate_import_data,
    parse_yaml,
)
from products.services.exceptions import ImportValidationError, InvalidYamlError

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

    def test_import_failure_rolls_back_all_changes(self):
        """Ошибка во время импорта откатывает всю транзакцию."""

        with patch(
            'products.services.importer.ProductInfo.objects.update_or_create',
            side_effect=RuntimeError('Ошибка базы данных'),
        ):
            with self.assertRaises(RuntimeError):
                import_from_yaml_stream(self.user, YAML_OK)

        self.assertEqual(Product.objects.count(), 0)
        self.assertEqual(ProductInfo.objects.count(), 0)
        self.assertEqual(Category.objects.count(), 0)
        self.assertEqual(ProductParameter.objects.count(), 0)
        self.assertFalse(Shop.objects.filter(user=self.user).exists())


    def test_existing_product_and_offer_are_updated(self):
        """Повторный импорт обновляет модель, цену и остаток."""

        import_from_yaml_stream(self.user, YAML_OK)

        updated_yaml = (
            YAML_OK
            .replace(b'model: "P1"', b'model: "P2"', 1)
            .replace(b'price: 100', b'price: 150', 1)
            .replace(b'quantity: 5', b'quantity: 8', 1)
        )

        stats = import_from_yaml_stream(
            self.user,
            updated_yaml,
        )

        info = ProductInfo.objects.get(external_id=1)

        self.assertEqual(info.price, 150)
        self.assertEqual(info.quantity, 8)
        self.assertEqual(info.product.model, 'P2')

        self.assertEqual(stats.products_created, 0)
        self.assertEqual(stats.products_reused, 2)
        self.assertEqual(stats.product_infos_updated, 2)


    def test_malformed_yaml_raises_error(self):
        """Некорректный YAML отклоняется."""

        with self.assertRaises(InvalidYamlError):
            import_from_yaml_stream(
                self.user,
                YAML_BROKEN,
            )


    def test_buyer_cannot_import_products(self):
        """Покупатель не может импортировать прайс."""

        buyer = User.objects.create_user(
            email='buyer@test.ru',
            password='x',
            type='buyer',
            is_active=True,
            username='buyer',
        )

        with self.assertRaises(ImportValidationError):
            import_from_yaml_stream(
                buyer,
                YAML_OK,
            )

        self.assertEqual(Product.objects.count(), 0)
        self.assertEqual(ProductInfo.objects.count(), 0)


    def test_duplicate_category_id_is_rejected(self):
        """Повторяющийся ID категории недопустим."""

        invalid_yaml = YAML_OK.replace(
            b'    name: "Cat A"',
            b'    name: "Cat A"\n'
            b'  - id: 1\n'
            b'    name: "Cat B"',
        )

        with self.assertRaises(ImportValidationError):
            import_from_yaml_stream(
                self.user,
                invalid_yaml,
            )

        self.assertEqual(Category.objects.count(), 0)



class ImporterValidationBranchesTestCase(TestCase):
    """Дополнительные проверки всех ветвей валидации импортера."""

    def _data(self):
        return yaml.safe_load(YAML_OK)

    def _assert_invalid(self, data):
        with self.assertRaises(ImportValidationError):
            validate_import_data(data)

    def test_root_must_be_dictionary(self):
        for value in (None, [], 'text', 123):
            with self.subTest(value=value):
                self._assert_invalid(value)

    def test_missing_required_top_level_fields(self):
        for key in ('shop', 'categories', 'goods'):
            data = self._data()
            del data[key]

            with self.subTest(key=key):
                self._assert_invalid(data)

    def test_invalid_shop_name(self):
        for value in (None, 123, '', '   ', 'S' * 51):
            data = self._data()
            data['shop'] = value

            with self.subTest(value=value):
                self._assert_invalid(data)

    def test_categories_and_goods_must_be_lists(self):
        for key in ('categories', 'goods'):
            data = self._data()
            data[key] = {}

            with self.subTest(key=key):
                self._assert_invalid(data)

    def test_category_must_be_dictionary(self):
        data = self._data()
        data['categories'] = ['category']

        self._assert_invalid(data)

    def test_category_required_fields(self):
        for missing in ('id', 'name'):
            data = self._data()
            del data['categories'][0][missing]

            with self.subTest(missing=missing):
                self._assert_invalid(data)

    def test_invalid_category_id(self):
        for value in (True, -1, 1.5, '1'):
            data = self._data()
            data['categories'][0]['id'] = value

            with self.subTest(value=value):
                self._assert_invalid(data)

    def test_duplicate_category_id(self):
        data = self._data()
        data['categories'].append({
            'id': 1,
            'name': 'Another category',
        })

        self._assert_invalid(data)

    def test_invalid_category_name(self):
        for value in (None, 123, '', '   ', 'C' * 41):
            data = self._data()
            data['categories'][0]['name'] = value

            with self.subTest(value=value):
                self._assert_invalid(data)

    def test_product_must_be_dictionary(self):
        data = self._data()
        data['goods'] = ['product']

        self._assert_invalid(data)

    def test_product_missing_required_fields(self):
        required = (
            'id', 'category', 'name',
            'price', 'price_rrc', 'quantity',
        )

        for key in required:
            data = self._data()
            del data['goods'][0][key]

            with self.subTest(key=key):
                self._assert_invalid(data)

    def test_invalid_product_integer_fields(self):
        fields = (
            'id', 'category',
            'price', 'price_rrc', 'quantity',
        )

        invalid_values = (True, -1, 1.5, '1')

        for field in fields:
            for value in invalid_values:
                data = self._data()
                data['goods'][0][field] = value

                with self.subTest(field=field, value=value):
                    self._assert_invalid(data)

    def test_invalid_product_name(self):
        for value in (None, 123, '', '   ', 'P' * 81):
            data = self._data()
            data['goods'][0]['name'] = value

            with self.subTest(value=value):
                self._assert_invalid(data)

    def test_invalid_product_model(self):
        for value in (123, None, 'M' * 81):
            data = self._data()
            data['goods'][0]['model'] = value

            with self.subTest(value=value):
                self._assert_invalid(data)

    def test_parameters_must_be_nonempty_dictionary(self):
        for value in (None, [], {}, 'Color'):
            data = self._data()
            data['goods'][0]['parameters'] = value

            with self.subTest(value=value):
                self._assert_invalid(data)

    def test_invalid_parameter_name(self):
        for key in (123, '', '   ', 'P' * 41):
            data = self._data()
            data['goods'][0]['parameters'] = {
                key: 'Black',
            }

            with self.subTest(key=key):
                self._assert_invalid(data)

    def test_invalid_parameter_value(self):
        data = self._data()
        data['goods'][0]['parameters'] = {
            'Color': [],
        }

        self._assert_invalid(data)

    def test_parameter_value_too_long(self):
        data = self._data()
        data['goods'][0]['parameters'] = {
            'Color': 'X' * 101,
        }

        self._assert_invalid(data)

    def test_product_category_must_exist(self):
        data = self._data()
        data['goods'][0]['category'] = 999

        self._assert_invalid(data)


class ImporterAdditionalBranchesTestCase(TestCase):
    """Проверки дополнительных сценариев непосредственно импорта."""

    def setUp(self):
        self.user = User.objects.create_user(
            email='extra@test.ru',
            password='x',
            type='shop',
            is_active=True,
            username='extra',
        )

    def _yaml(self, data):
        return yaml.safe_dump(
            data,
            allow_unicode=True,
        ).encode('utf-8')

    def test_invalid_yaml_raises_invalid_yaml_error(self):
        with self.assertRaises(InvalidYamlError):
            parse_yaml(YAML_BROKEN)

    def test_non_shop_cannot_import(self):
        buyer = User.objects.create_user(
            email='buyer_extra@test.ru',
            password='x',
            type='buyer',
            is_active=True,
            username='buyer_extra',
        )

        with self.assertRaises(ImportValidationError):
            import_from_yaml_stream(buyer, YAML_OK)

        self.assertEqual(Product.objects.count(), 0)

    def test_existing_shop_name_is_updated(self):
        shop = Shop.objects.create(
            user=self.user,
            name='Old Shop',
        )

        data = yaml.safe_load(YAML_OK)
        import_from_yaml_stream(self.user, self._yaml(data))

        shop.refresh_from_db()

        self.assertEqual(shop.name, 'Test Shop')

    def test_existing_category_is_linked_to_shop(self):
        category = Category.objects.create(name='Cat A')

        stats = import_from_yaml_stream(
            self.user,
            YAML_OK,
        )

        self.assertTrue(category.shops.filter(pk=self.user.shop.pk).exists())
        self.assertEqual(stats.categories_created, 0)
        self.assertEqual(stats.categories_linked, 1)

    def test_existing_parameter_is_reused(self):
        Parameter.objects.create(name='Color')

        stats = import_from_yaml_stream(
            self.user,
            YAML_OK,
        )

        self.assertEqual(stats.parameters_created, 0)
        self.assertEqual(Parameter.objects.filter(name='Color').count(), 1)

    def test_existing_product_model_is_updated(self):
        import_from_yaml_stream(self.user, YAML_OK)

        product = Product.objects.get(name='Phone', parameters__value='Black')

        data = yaml.safe_load(YAML_OK)
        data['goods'][0]['model'] = 'New Model'

        stats = import_from_yaml_stream(
            self.user,
            self._yaml(data),
        )

        product.refresh_from_db()

        self.assertEqual(product.model, 'New Model')
        self.assertEqual(stats.products_reused, 2)
        self.assertEqual(stats.products_created, 0)
