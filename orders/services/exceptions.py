class OrderError(Exception):
    """Базовое исключение при работе с заказами."""


class CartError(OrderError):
    """Ошибка при работе с корзиной."""


class CheckoutError(OrderError):
    """Ошибка при подтверждении заказа."""