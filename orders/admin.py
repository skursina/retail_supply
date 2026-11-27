
from django.contrib import admin, messages
from django.db import transaction

from .models import Order, OrderItem
from .services.emails import send_status_changed_to_buyer
from .services.status import change_order_status, OrderStatusError


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 0
    readonly_fields = ('product_info', 'quantity')
    can_delete = False


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = (
        'id', 'user', 'dt', 'state', 'contact', 'total_sum_display',
    )
    list_filter = ('state', 'dt')
    search_fields = ('user__email', 'id')
    readonly_fields = (
        'dt', 'user', 'state', 'total_sum_display',
    )
    inlines = [OrderItemInline]

    actions = [
        'mark_confirmed',
        'mark_assembled',
        'mark_sent',
        'mark_delivered',
        'mark_canceled',
    ]

    def total_sum_display(self, obj):
        return obj.total_sum

    total_sum_display.short_description = 'Сумма'

    def get_queryset(self, request):
        qs = super().get_queryset(request)

        if request.user.is_superuser:
            return qs

        shop = getattr(request.user, 'shop', None)

        if shop is None:
            return qs.none()

        return qs.filter(
            ordered_items__product_info__shop=shop
        ).distinct()

    def _bulk_set_state(self, request, queryset, state, label):
        updated = 0
        skipped = 0

        for order_id in queryset.values_list('pk', flat=True):
            try:
                order, changed = change_order_status(
                    order_id,
                    state,
                )

                if changed:
                    updated += 1

                    transaction.on_commit(
                        lambda order=order: send_status_changed_to_buyer(order)
                    )
                else:
                    skipped += 1

            except OrderStatusError as exc:
                skipped += 1

                self.message_user(
                    request,
                    f'Заказ №{order_id}: {exc}',
                    messages.WARNING,
                )

        self.message_user(
            request,
            f'{updated} заказов переведено в «{label}». '
            f'Пропущено: {skipped}.',
            messages.SUCCESS if updated else messages.WARNING,
        )

    @admin.action(description='Отметить как «Подтверждён»')
    def mark_confirmed(self, request, queryset):
        self._bulk_set_state(
            request, queryset, 'confirmed', 'Подтверждён',
        )

    @admin.action(description='Отметить как «Собран»')
    def mark_assembled(self, request, queryset):
        self._bulk_set_state(
            request, queryset, 'assembled', 'Собран',
        )

    @admin.action(description='Отметить как «Отправлен»')
    def mark_sent(self, request, queryset):
        self._bulk_set_state(
            request, queryset, 'sent', 'Отправлен',
        )

    @admin.action(description='Отметить как «Доставлен»')
    def mark_delivered(self, request, queryset):
        self._bulk_set_state(
            request, queryset, 'delivered', 'Доставлен',
        )

    @admin.action(description='Отменить заказ')
    def mark_canceled(self, request, queryset):
        if not request.user.is_superuser:
            self.message_user(
                request,
                'Поставщик не может отменять общий заказ.',
                messages.ERROR,
            )
            return

        self._bulk_set_state(
            request, queryset, 'canceled', 'Отменён',
        )
