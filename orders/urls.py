from django.contrib import admin
from django.urls import path, include

urlpatterns = [
    path('admin/', admin.site.urls),
    path('api/', include('products.urls')),
    path('api/', include('users.urls')),     # создадим на этапе 4
    path('api/', include('orders.urls')),    # создадим на этапе 4
]