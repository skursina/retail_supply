import logging

from django.utils import timezone
from datetime import timedelta
from rest_framework import status
from rest_framework.authtoken.models import Token
from rest_framework.generics import (
    ListCreateAPIView, RetrieveUpdateDestroyAPIView,
)
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import ConfirmEmailToken, User
from .serializers import (
    ConfirmEmailSerializer, ContactSerializer, LoginSerializer,
    RegisterSerializer, UserSerializer,
)
from .services.emails import send_confirmation_email

logger = logging.getLogger(__name__)

CONFIRM_TOKEN_TTL = timedelta(days=3)



class RegisterView(APIView):
    """POST /api/register/ — регистрация покупателя или поставщика."""
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = RegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        # Создаём пользователя
        user = serializer.save()

        # Создаём токен подтверждения
        token = ConfirmEmailToken.objects.create(user=user)

        # Отправляем письмо
        email_sent = send_confirmation_email(user, token.key)

        if not email_sent:
            logger.error(
                'Регистрация отменена: не удалось отправить письмо пользователю %s',
                user.email,
            )

            # Удаляем токен и пользователя,
            # чтобы пользователь мог повторить регистрацию
            token.delete()
            user.delete()

            return Response(
                {
                    'Status': False,
                    'Error': 'Не удалось отправить письмо подтверждения. '
                             'Попробуйте зарегистрироваться позднее.',
                },
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        logger.info(
            'Пользователь %s успешно зарегистрирован. Ожидается подтверждение email.',
            user.email,
        )

        return Response(
            {
                'Status': True,
                'user': UserSerializer(user).data,
                'detail': 'На указанный email отправлено письмо '
                          'с токеном подтверждения.',
            },
            status=status.HTTP_201_CREATED,
        )



class ConfirmEmailView(APIView):
    """POST /api/register/confirm/ — подтверждение email по токену."""
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = ConfirmEmailSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        token_key = serializer.validated_data['token']

        try:
            token = ConfirmEmailToken.objects.select_related('user').get(key=token_key)
        except ConfirmEmailToken.DoesNotExist:
            return Response({'Status': False, 'Error': 'Неверный токен.'},
                            status=status.HTTP_400_BAD_REQUEST)

        if timezone.now() - token.created_at > CONFIRM_TOKEN_TTL:
            token.delete()
            return Response({'Status': False, 'Error': 'Токен истёк. Запросите новый.'},
                            status=status.HTTP_400_BAD_REQUEST)

        user = token.user
        if token.user.is_active:
            token.delete()  
            return Response({'Status': True, 'detail': 'Email уже подтверждён.'})
        
        user.is_active = True
        user.save(update_fields=['is_active'])
        token.delete()

        return Response({'Status': True, 'detail': 'Email подтверждён, можно входить.'})


class LoginView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        email = serializer.validated_data['email']
        password = serializer.validated_data['password']

        # Достаём пользователя напрямую — не через authenticate(),
        # чтобы различать «нет такого / неверный пароль» и «email не подтверждён»
        try:
            user = User.objects.get(email=email)
        except User.DoesNotExist:
            return Response({'Status': False, 'Error': 'Неверный email или пароль.'},
                            status=status.HTTP_401_UNAUTHORIZED)

        if not user.check_password(password):
            return Response({'Status': False, 'Error': 'Неверный email или пароль.'},
                            status=status.HTTP_401_UNAUTHORIZED)

        if not user.is_active:
            return Response({'Status': False, 'Error': 'Email не подтверждён.'},
                            status=status.HTTP_403_FORBIDDEN)

        token, _ = Token.objects.get_or_create(user=user)
        return Response({'Status': True, 'token': token.key,
                         'user': UserSerializer(user).data})

class LogoutView(APIView):
    """POST /api/logout/ — инвалидация токена."""
    permission_classes = [IsAuthenticated]

    def post(self, request):
        Token.objects.filter(user=request.user).delete()
        return Response({'Status': True})


class ProfileView(APIView):
    """GET /api/profile/ — профиль текущего пользователя."""
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response(UserSerializer(request.user).data)


class ContactListCreateView(ListCreateAPIView):
    """GET /api/contacts/ — список, POST /api/contacts/ — создание."""
    serializer_class = ContactSerializer
    permission_classes = [IsAuthenticated]
    pagination_class = None

    def get_queryset(self):
        return self.request.user.contacts.all().order_by('id')

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)


class ContactDetailView(RetrieveUpdateDestroyAPIView):
    """GET/PUT/DELETE /api/contacts/<id>/ — только свои контакты."""
    serializer_class = ContactSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        return self.request.user.contacts.all()


# ============================================================
# Магазин (поставщик)
# ============================================================

class ShopProfileView(APIView):
    """
    GET /api/shop/ — информация о своём магазине.
    Доступ: только type='shop'.
    """
    permission_classes = [IsAuthenticated]

    def get(self, request):
        if request.user.type != 'shop':
            return Response(
                {'Status': False, 'Error': 'Только для поставщиков.'},
                status=status.HTTP_403_FORBIDDEN,
            )
        shop = getattr(request.user, 'shop', None)
        if shop is None:
            return Response(
                {'Status': False, 'Error': 'Магазин не найден.'},
                status=status.HTTP_404_NOT_FOUND,
            )
        return Response({
            'id': shop.id,
            'name': shop.name,
            'url': shop.url,
            'state': shop.state,
            'products_count': shop.product_infos.count(),
            'orders_count': shop.orders_count if hasattr(shop, 'orders_count') else None,
        })


class ShopStateView(APIView):
    """
    PUT /api/shop/state/  Body: {"state": true | false}
    Включает/отключает приём заказов магазином.
    Доступ: только type='shop', только свой магазин.
    """
    permission_classes = [IsAuthenticated]

    def put(self, request):
        if request.user.type != 'shop':
            return Response(
                {'Status': False, 'Error': 'Только для поставщиков.'},
                status=status.HTTP_403_FORBIDDEN,
            )
        shop = getattr(request.user, 'shop', None)
        if shop is None:
            return Response(
                {'Status': False, 'Error': 'Магазин не найден.'},
                status=status.HTTP_404_NOT_FOUND,
            )

        state = request.data.get('state')
        if not isinstance(state, bool):
            return Response(
                {'Status': False, 'Error': 'Поле "state" должно быть true/false.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if shop.state == state:
            return Response({'Status': True, 'state': shop.state, 'changed': False})

        shop.state = state
        shop.save(update_fields=['state'])
        return Response({'Status': True, 'state': shop.state, 'changed': True})