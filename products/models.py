from django.db import models


class Category(models.Model):
    """Категории товаров"""

    name = models.CharField(max_length=40, verbose_name='Название')
    shops = models.ManyToManyField(
        'users.Shop',
        verbose_name='Магазины',
        related_name='categories',
        blank=True,
    )

    class Meta:
        verbose_name = 'Категория'
        verbose_name_plural = 'Список категорий'
        ordering = ('-name',)

    def __str__(self):
        return self.name


class Parameter(models.Model):
    """Справочник параметров: 'Цвет', 'Память' и т.д."""

    name = models.CharField(max_length=40, verbose_name='Название')

    class Meta:
        verbose_name = 'Название параметра'
        verbose_name_plural = 'Список параметров'
        ordering = ('-name',)

    def __str__(self):
        return self.name


class Product(models.Model):
    """
    Обобщённый товар (SKU).
    Характеристики (цвет, память и т.п.) относятся к Product и задаются через ProductParameter. 
    Уникальность продукта — (name, category, набор параметров), см. find_by_params().
    """

    name = models.CharField(max_length=80, verbose_name='Название')
    category = models.ForeignKey(
        Category,
        verbose_name='Категория',
        related_name='products',
        on_delete=models.CASCADE,
    )
    model = models.CharField(max_length=80, verbose_name='Модель', blank=True)

    class Meta:
        verbose_name = 'Товар'
        verbose_name_plural = 'Список товаров'
        ordering = ('-name',)

    def __str__(self):
        return self.name

    @classmethod
    def find_by_params(cls, name, category, params: dict):
        """
        Ищет Product с таким же именем, категорией и точным набором параметров.
        Возвращает Product или None.
        params: {'Цвет': 'Черный', 'Память': '512GB'}
        """

        candidates = cls.objects.filter(
            name=name, category=category,
        ).prefetch_related('parameters__parameter')
        for product in candidates:
            existing = {
                pp.parameter.name: pp.value
                for pp in product.parameters.all()
            }
            if existing == params:
                return product
        return None


class ProductParameter(models.Model):
    """
    Значение параметра обобщённого товара.
    Например: product='Смартфон iPhone 17 Pro Max', parameter='Цвет', value='Черный'.
    """

    product = models.ForeignKey(
        Product,
        verbose_name='Продукт',
        related_name='parameters',
        on_delete=models.CASCADE,
    )
    parameter = models.ForeignKey(
        Parameter,
        verbose_name='Параметр',
        related_name='product_parameters',
        on_delete=models.CASCADE,
    )
    value = models.CharField(max_length=100, verbose_name='Значение')

    class Meta:
        verbose_name = 'Параметр товара'
        verbose_name_plural = 'Список параметров товаров'
        constraints = [
            models.UniqueConstraint(
                fields=['product', 'parameter'],
                name='unique_product_parameter',
            ),
        ]

    def __str__(self):
        return f'{self.parameter.name}: {self.value}'


class ProductInfo(models.Model):
    """
    Предложение поставщика (оффер) на конкретный Product.
    Один Product может иметь несколько ProductInfo от разных магазинов.
    """

    product = models.ForeignKey(
        Product,
        verbose_name='Товар',
        related_name='product_infos',
        on_delete=models.CASCADE,
    )
    shop = models.ForeignKey(
        'users.Shop',
        verbose_name='Магазин',
        related_name='product_infos',
        on_delete=models.CASCADE,
    )
    external_id = models.PositiveIntegerField(verbose_name='Внешний ИД')
    quantity = models.PositiveIntegerField(verbose_name='Количество')
    price = models.PositiveIntegerField(verbose_name='Цена')
    price_rrc = models.PositiveIntegerField(verbose_name='Рекомендуемая розничная цена')

    class Meta:
        verbose_name = 'Информация о товаре от поставщика'
        verbose_name_plural = 'Список предложений поставщиков'
        constraints = [
            models.UniqueConstraint(
                fields=['product', 'shop', 'external_id'],
                name='unique_product_info',
            ),
        ]

    def __str__(self):
        return f'{self.product.name} @ {self.shop.name} — {self.price}'