from django.contrib import admin
from .models import Category, Product, ProductInfo, Parameter, ProductParameter


class ProductParameterInline(admin.TabularInline):
    model = ProductParameter
    extra = 1


class ProductInfoInline(admin.TabularInline):
    model = ProductInfo
    extra = 0
    readonly_fields = ('external_id', 'quantity', 'price', 'price_rrc')

    def get_queryset(self, request):
        return super().get_queryset(request).select_related('shop')


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ('id', 'name', 'category', 'model', 'params_display')
    list_filter = ('category',)
    search_fields = ('name', 'model')
    inlines = [ProductParameterInline, ProductInfoInline]
    list_select_related = ('category',)

    def params_display(self, obj):
        params = obj.parameters.all()
        if not params:
            return '—'
        return ', '.join(f'{p.parameter.name}: {p.value}' for p in params)
    
    params_display.short_description = 'Параметры'
    change_list_template = 'change_list.html'

    def get_queryset(self, request):
        qs = super().get_queryset(request).prefetch_related('parameters__parameter')
        if request.user.is_superuser:
            return qs
        shop = getattr(request.user, 'shop', None)
        if shop is None:
            return qs.none()
        return qs.filter(product_infos__shop=shop).distinct()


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
    list_select_related = ('product', 'shop')