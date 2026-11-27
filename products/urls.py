from django.urls import path
from .views import (
    PartnerUpdate, PartnerUpdateFileView, 
    ProductDetailView, ProductListView,
    ParametersListView,
)

app_name = 'products'

urlpatterns = [
    path('products/', ProductListView.as_view(), name='product-list'),
    path('products/parameters/', ParametersListView.as_view(), name='parameters-list'),
    path('products/<int:pk>/', ProductDetailView.as_view(), name='product-detail'),
    path('partner/update/', PartnerUpdate.as_view(), name='partner-update'),
    path('partner/upload/', PartnerUpdateFileView.as_view(), name='partner-upload'),
]