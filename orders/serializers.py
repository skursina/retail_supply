from rest_framework import serializers

from .models import Order, OrderItem


class CartItemSerializer(serializers.ModelSerializer):
    product_name = serializers.CharField(source='product_info.product.name', read_only=True)
    shop = serializers.CharField(source='product_info.shop.name', read_only=True)

    price = serializers.SerializerMethodField()
    def get_price(self, obj):
        if obj.order.state == 'basket':
            return obj.product_info.price

        return obj.price_at_purchase
    
    sum = serializers.IntegerField(read_only=True)

    class Meta:
        model = OrderItem
        fields = ('id', 'product_info', 'product_name', 'shop',
                  'price', 'quantity', 'sum')
        read_only_fields = ('id', 'product_info', 'product_name',
                            'shop', 'price', 'sum')


class CartSerializer(serializers.ModelSerializer):
    items = CartItemSerializer(source='ordered_items', many=True, read_only=True)
    total_sum = serializers.IntegerField(read_only=True)
    items_count = serializers.SerializerMethodField()

    class Meta:
        model = Order
        fields = ('id', 'state', 'items', 'total_sum', 'items_count')

    def get_items_count(self, obj):
        return sum(i.quantity for i in obj.ordered_items.all())



class OrderSerializer(serializers.ModelSerializer):
    items = serializers.SerializerMethodField()
    total_sum = serializers.SerializerMethodField()
    contact = serializers.StringRelatedField(read_only=True)

    class Meta:
        model = Order
        fields = ('id', 'dt', 'state', 'contact', 'items', 'total_sum')

    def get_visible_items(self, obj):
        request = self.context.get('request')

        if request is None:
            return obj.ordered_items.all()

        user = request.user

        # Администратор видит весь заказ.
        if user.is_staff:
            return obj.ordered_items.all()

        # Поставщик видит только собственные позиции.
        if user.type == 'shop':
            shop = getattr(user, 'shop', None)

            if shop is None:
                return []

            return [
                item
                for item in obj.ordered_items.all()
                if item.product_info.shop_id == shop.pk
            ]

        # Покупатель видит все позиции своего заказа.
        return obj.ordered_items.all()

    def get_items(self, obj):
        items = self.get_visible_items(obj)

        return CartItemSerializer(
            items,
            many=True,
            context=self.context,
        ).data

    def get_total_sum(self, obj):
        items = self.get_visible_items(obj)
        return sum(item.sum for item in items)


class OrderStatusUpdateSerializer(serializers.Serializer):
    state = serializers.ChoiceField(choices=[
        'new', 'confirmed', 'assembled', 'sent', 'delivered', 'canceled',
    ])