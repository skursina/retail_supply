from django.contrib import admin
from .models import Category, Product, ProductInfo, Parameter, ProductParameter


class ProductParameterInline(admin.TabularInline):
    model = ProductParameter
    extra = 1


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ('id', 'name', 'category', 'model')
    list_filter = ('category',)
    search_fields = ('name',)
    inlines = [ProductParameterInline]


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ('id', 'name')
    search_fields = ('name',)
    filter_horizontal = ('shops',)


@admin.register(Parameter)
class ParameterAdmin(admin.ModelAdmin):
    list_display = ('id', 'name')
    search_fields = ('name',)


@admin.register(ProductInfo)
class ProductInfoAdmin(admin.ModelAdmin):
    list_display = ('id', 'product', 'shop', 'external_id', 'quantity', 'price', 'price_rrc')
    list_filter = ('shop',)
    search_fields = ('product__name',)