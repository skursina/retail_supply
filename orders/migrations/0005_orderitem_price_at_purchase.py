
from django.db import migrations, models


def fill_existing_prices(apps, schema_editor):
    """
    Заполняет цену для уже оформленных заказов.

    Для старых заказов используем текущую цену ProductInfo,
    поскольку историческая цена ранее не сохранялась.

    Корзины оставляем без зафиксированной цены.
    """

    OrderItem = apps.get_model('orders', 'OrderItem')

    db_alias = schema_editor.connection.alias

    items = (
        OrderItem.objects.using(db_alias)
        .select_related('product_info')
        .exclude(order__state='basket')
        .iterator(chunk_size=500)
    )

    batch = []

    for item in items:
        item.price_at_purchase = item.product_info.price
        batch.append(item)

        if len(batch) >= 500:
            OrderItem.objects.using(db_alias).bulk_update(
                batch,
                ['price_at_purchase'],
                batch_size=500,
            )
            batch.clear()

    if batch:
        OrderItem.objects.using(db_alias).bulk_update(
            batch,
            ['price_at_purchase'],
            batch_size=500,
        )


class Migration(migrations.Migration):

    dependencies = [
        ('orders', '0004_alter_orderitem_product_info'),
    ]

    operations = [
        migrations.AddField(
            model_name='orderitem',
            name='price_at_purchase',
            field=models.PositiveIntegerField(
                blank=True,
                null=True,
                verbose_name='Цена на момент покупки',
            ),
        ),
        migrations.RunPython(
            fill_existing_prices,
            migrations.RunPython.noop,
        ),
    ]
