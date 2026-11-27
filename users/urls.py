from django.urls import path, include
from .views import (
    ConfirmEmailView, ContactDetailView, ContactListCreateView,
    LoginView, LogoutView, ProfileView, RegisterView,
    ShopProfileView, ShopStateView,
)

app_name = 'users'

urlpatterns = [
    path('register/', RegisterView.as_view(), name='register'),
    path('register/confirm/', ConfirmEmailView.as_view(), name='register-confirm'),
    path('login/', LoginView.as_view(), name='login'),
    path('logout/', LogoutView.as_view(), name='logout'),
    path('profile/', ProfileView.as_view(), name='profile'),
    path('password_reset/', include('django_rest_passwordreset.urls', namespace='password_reset')),
    path('contacts/', ContactListCreateView.as_view(), name='contacts'),
    path('contacts/<int:pk>/', ContactDetailView.as_view(), name='contact-detail'),
    path('shop/', ShopProfileView.as_view(), name='shop-profile'),
    path('shop/state/', ShopStateView.as_view(), name='shop-state'),
]