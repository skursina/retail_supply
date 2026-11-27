from django.db import transaction
from django.db.models import Prefetch

from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.generics import ListAPIView, RetrieveAPIView

from .serializers import CartSerializer, OrderSerializer, OrderStatusUpdateSerializer
from products.models import ProductInfo
from .models import Order, OrderItem
from .services.checkout import confirm_order
from .services.emails import send_order_confirmed_to_buyer, send_new_order_to_admins, send_status_changed_to_buyer
from .services.exceptions import CheckoutError, CartError
from .services.cart import (
    add_to_cart, get_or_create_basket, remove_cart_item, update_cart_item,
)
from .services.status import change_order_status, OrderStatusError


class CartView(APIView):
    """
    GET  /api/cart/  — просмотр корзины
    POST /api/cart/  — добавить товар
    Body POST: {"product_info": <id>, "quantity": 2}
    """
    permission_classes = [IsAuthenticated]

    def get(self, request):
        basket = get_or_create_basket(request.user)
        basket = Order.objects.prefetch_related(
            Prefetch(
                'ordered_items',
                queryset=OrderItem.objects.select_related(
                    'product_info__product', 'product_info__shop',
                ),
            ),
        ).get(pk=basket.pk)
        return Response(CartSerializer(basket).data)

    def post(self, request):
        if request.user.type != 'buyer':
            return Response({'Status': False, 'Error': 'Только для покупателей.'},
                            status=status.HTTP_403_FORBIDDEN)
        product_info_id = request.data.get('product_info')
        quantity = int(request.data.get('quantity', 1))
        if not product_info_id:
            return Response({'Status': False, 'Error': 'Не указан product_info.'},
                            status=status.HTTP_400_BAD_REQUEST)
        try:
            item = add_to_cart(request.user, product_info_id, quantity)
        except CartError as exc:
            return Response({'Status': False, 'Error': str(exc)},
                            status=status.HTTP_400_BAD_REQUEST)
        return Response({'Status': True, 'item_id': item.id}, status=status.HTTP_201_CREATED)


class CartItemView(APIView):
    """
    PUT    /api/cart/items/<id>/  — изменить количество
    DELETE /api/cart/items/<id>/  — удалить позицию
    """
    permission_classes = [IsAuthenticated]

    def put(self, request, pk):
        quantity = int(request.data.get('quantity', 0))
        try:
            item = update_cart_item(request.user, pk, quantity)
        except CartError as exc:
            return Response({'Status': False, 'Error': str(exc)},
                            status=status.HTTP_400_BAD_REQUEST)
        return Response({'Status': True, 'quantity': item.quantity})

    def delete(self, request, pk):
        try:
            remove_cart_item(request.user, pk)
        except CartError as exc:
            return Response({'Status': False, 'Error': str(exc)},
                            status=status.HTTP_404_NOT_FOUND)
        return Response(status=status.HTTP_204_NO_CONTENT)


def _orders_prefetch():
    return Prefetch(
        'ordered_items',
        queryset=OrderItem.objects.select_related(
            'product_info__product', 'product_info__shop',
        ),
    )


class OrderConfirmView(APIView):
    """POST /api/order/confirm/  Body: {"contact": <id>}"""
    permission_classes = [IsAuthenticated]

    def post(self, request):
        if request.user.type != 'buyer':
            return Response({'Status': False, 'Error': 'Только для покупателей.'},
                            status=status.HTTP_403_FORBIDDEN)
        contact_id = request.data.get('contact')
        if not contact_id:
            return Response({'Status': False, 'Error': 'Не указан contact.'},
                            status=status.HTTP_400_BAD_REQUEST)
        try:
            order = confirm_order(request.user, int(contact_id))
        except CheckoutError as exc:
            return Response({'Status': False, 'Error': str(exc)},
                            status=status.HTTP_400_BAD_REQUEST)

        # Синхронная отправка email. На этапе 7 заменим на .delay()
        order.refresh_from_db()
        send_order_confirmed_to_buyer(order)
        send_new_order_to_admins(order)

        return Response({'Status': True, 'order_id': order.id},
                        status=status.HTTP_201_CREATED)


class OrderListView(ListAPIView):
    """
    GET /api/orders/
    Для buyer — свои заказы (кроме корзины).
    Для shop — заказы, где есть хотя бы одна позиция из его прайса.
    """
    permission_classes = [IsAuthenticated]
    serializer_class = OrderSerializer

    def get_queryset(self):
        qs = (
            Order.objects
            .prefetch_related(_orders_prefetch())
            .select_related('contact')
        )
        user = self.request.user

        if user.type == 'shop':
            shop = getattr(user, 'shop', None)
            if shop is None:
                return qs.none()
            return qs.filter(
                ordered_items__product_info__shop=shop,
                state__in=['new', 'confirmed', 'assembled',
                           'sent', 'delivered', 'canceled'],
            ).distinct()

        return qs.filter(user=user).exclude(state='basket')


class OrderDetailView(RetrieveAPIView):
    """GET /api/orders/<id>/"""

    permission_classes = [IsAuthenticated]
    serializer_class = OrderSerializer

    def get_queryset(self):
        qs = (
            Order.objects
            .prefetch_related(_orders_prefetch())
            .select_related('contact')
        )
        user = self.request.user

        if user.type == 'shop':
            shop = getattr(user, 'shop', None)
            if shop is None:
                return qs.none()
            return qs.filter(
                ordered_items__product_info__shop=shop,
                state__in=['new', 'confirmed', 'assembled',
                           'sent', 'delivered', 'canceled'],
            ).distinct()

        return qs.filter(user=user).exclude(state='basket')



class OrderStatusUpdateView(APIView):
    """PUT /api/orders/<id>/status/ Body: {"state": "confirmed"}"""
    permission_classes = [IsAuthenticated]

    def put(self, request, pk):
        serializer = OrderStatusUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        new_state = serializer.validated_data['state']

        user = request.user

        # Поставщик может работать только со своими заказами.
        if user.type == 'shop':
            shop = getattr(user, 'shop', None)

            if shop is None:
                return Response(
                    {'Status': False, 'Error': 'Нет магазина.'},
                    status=status.HTTP_403_FORBIDDEN,
                )

            has_access = Order.objects.filter(
                pk=pk,
                ordered_items__product_info__shop=shop,
            ).exists()

            if not has_access:
                return Response(
                    {'Status': False, 'Error': 'Заказ не найден.'},
                    status=status.HTTP_404_NOT_FOUND,
                )

            # Поставщик не может отменять общий заказ.
            if new_state == 'canceled':
                return Response(
                    {
                        'Status': False,
                        'Error': 'Отменять общий заказ может только администратор.',
                    },
                    status=status.HTTP_403_FORBIDDEN,
                )

        elif not user.is_staff:
            return Response(
                {'Status': False, 'Error': 'Нет прав.'},
                status=status.HTTP_403_FORBIDDEN,
            )

        try:
            order, changed = change_order_status(pk, new_state)

        except OrderStatusError as exc:
            return Response(
                {'Status': False, 'Error': str(exc)},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Отправляем уведомление только после успешного изменения.
        if changed:
            transaction.on_commit(
                lambda: send_status_changed_to_buyer(order)
            )

        return Response({
            'Status': True,
            'state': order.state,
            'changed': changed,
        })
