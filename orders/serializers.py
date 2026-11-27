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
    items = CartItemSerializer(source='ordered_items', many=True, read_only=True)
    total_sum = serializers.IntegerField(read_only=True)
    contact = serializers.StringRelatedField(read_only=True)

    class Meta:
        model = Order
        fields = ('id', 'dt', 'state', 'contact', 'items', 'total_sum')


class OrderStatusUpdateSerializer(serializers.Serializer):
    state = serializers.ChoiceField(choices=[
        'new', 'confirmed', 'assembled', 'sent', 'delivered', 'canceled',
    ])