from django.conf import settings
from django.db import models


STATE_CHOICES = (
    ('basket', 'Корзина'),
    ('new', 'Новый'),
    ('confirmed', 'Подтверждён'),
    ('assembled', 'Собран'),
    ('sent', 'Отправлен'),
    ('delivered', 'Доставлен'),
    ('canceled', 'Отменён'),
)


class Order(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name='Пользователь',
        related_name='orders',
        on_delete=models.CASCADE,
    )
    dt = models.DateTimeField(auto_now_add=True)
    state = models.CharField(
        verbose_name='Статус',
        choices=STATE_CHOICES,
        max_length=15,
        default='basket',
    )
    contact = models.ForeignKey(
        'users.Contact',
        verbose_name='Контакт',
        blank=True,
        null=True,
        on_delete=models.SET_NULL,
    )

    class Meta:
        verbose_name = 'Заказ'
        verbose_name_plural = 'Список заказов'
        ordering = ('-dt',)
        constraints = [
            models.UniqueConstraint(
                fields=['user'],
                condition=models.Q(state='basket'),
                name='unique_user_basket',
            ),
        ]

    def __str__(self):
        return f'Заказ №{self.pk} от {self.dt:%Y-%m-%d %H:%M}'

    @property
    def total_sum(self):
        return sum(item.sum for item in self.ordered_items.all())


class OrderItem(models.Model):
    order = models.ForeignKey(
        Order,
        verbose_name='Заказ',
        related_name='ordered_items',
        on_delete=models.CASCADE,
    )
    product_info = models.ForeignKey(
        'products.ProductInfo',
        verbose_name='Информация о продукте',
        related_name='ordered_items',
        on_delete=models.PROTECT,   # запрет на удаление, если есть заказы
    )
    price_at_purchase = models.PositiveIntegerField(
        verbose_name='Цена на момент покупки',
        null=True,
        blank=True,
    )
    quantity = models.PositiveIntegerField(verbose_name='Количество', default=1)

    class Meta:
        verbose_name = 'Заказанная позиция'
        verbose_name_plural = 'Список заказанных позиций'
        constraints = [
            models.UniqueConstraint(
                fields=['order', 'product_info'],
                name='unique_order_item',
            ),
        ]

    def __str__(self):
        return f'{self.product_info.product.name} × {self.quantity}'

    @property
    def sum(self):
        if self.order.state == 'basket':
            price = self.product_info.price
        else:
            price = self.price_at_purchase

        return self.quantity * price