from rest_framework import serializers

from .models import (
    Category, Parameter, Product, ProductInfo, ProductParameter,
)


class CategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = Category
        fields = ('id', 'name')


class ParameterSerializer(serializers.ModelSerializer):
    class Meta:
        model = Parameter
        fields = ('id', 'name')


class ProductParameterSerializer(serializers.ModelSerializer):
    name = serializers.CharField(source='parameter.name', read_only=True)

    class Meta:
        model = ProductParameter
        fields = ('name', 'value')


class ProductInfoSerializer(serializers.ModelSerializer):
    """Оффер конкретного поставщика."""
    
    shop = serializers.CharField(source='shop.name', read_only=True)
    shop_id = serializers.IntegerField(source='shop.id', read_only=True)
    shop_state = serializers.BooleanField(source='shop.state', read_only=True)

    class Meta:
        model = ProductInfo
        fields = ('id', 'shop', 'shop_id', 'shop_state',
                  'external_id', 'quantity', 'price', 'price_rrc')


class ProductListSerializer(serializers.ModelSerializer):
    """Лёгкое представление для каталога."""

    category = serializers.CharField(source='category.name', read_only=True)
    parameters = ProductParameterSerializer(many=True, read_only=True)  
    min_price = serializers.SerializerMethodField()
    offers_count = serializers.SerializerMethodField()

    class Meta:
        model = Product
        fields = ('id', 'name', 'category', 'model', 'parameters',
                  'min_price', 'offers_count')

    def get_min_price(self, obj):
        infos = list(obj.product_infos.all())
        return min((i.price for i in infos), default=None)

    def get_offers_count(self, obj):
        return len(obj.product_infos.all())


class ProductDetailSerializer(ProductListSerializer):
    """Детальное представление — с офферами."""

    infos = ProductInfoSerializer(source='product_infos', many=True, read_only=True)

    class Meta(ProductListSerializer.Meta):
        fields = ProductListSerializer.Meta.fields + ('infos',)