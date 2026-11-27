import logging
import ipaddress
import socket
from urllib.parse import urlsplit

from django.db.models import Prefetch
from django.core.validators import URLValidator
from django.core.exceptions import ValidationError
from requests import get
from requests.exceptions import RequestException
from rest_framework import status
from rest_framework.generics import ListAPIView, RetrieveAPIView
from rest_framework.parsers import MultiPartParser, FormParser
from rest_framework.permissions import IsAuthenticated, AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.filters import SearchFilter, OrderingFilter

from .models import Product, ProductInfo, Parameter
from .serializers import ProductDetailSerializer, ProductListSerializer, ParameterSerializer
from .services.importer import import_from_yaml_stream
from .services.exceptions import (
    InvalidYamlError, ImportValidationError, ProductImportError,
)


logger = logging.getLogger(__name__)


MAX_YAML_SIZE = 5 * 1024 * 1024  # 5 МБ


def validate_import_url(url):
    """
    Проверяет URL перед загрузкой прайса.
    Разрешает только HTTPS и публичные IP-адреса.
    """

    if not isinstance(url, str):
        raise ValueError('URL должен быть строкой.')

    try:
        parsed = urlsplit(url)
    except ValueError:
        raise ValueError('Некорректный URL.')

    if parsed.scheme != 'https':
        raise ValueError('Разрешены только HTTPS-ссылки.')

    if not parsed.hostname:
        raise ValueError('Не указан адрес сервера.')

    if parsed.username or parsed.password:
        raise ValueError('URL с учётными данными запрещён.')

    try:
        port = parsed.port or 443
    except ValueError:
        raise ValueError('Некорректный порт.')

    if port != 443:
        raise ValueError('Разрешён только порт HTTPS 443.')

    try:
        addresses = socket.getaddrinfo(
            parsed.hostname,
            port,
            type=socket.SOCK_STREAM,
        )
    except socket.gaierror:
        raise ValueError('Не удалось определить IP-адрес сервера.')

    if not addresses:
        raise ValueError('Сервер не имеет доступных IP-адресов.')

    for address in addresses:
        ip = ipaddress.ip_address(address[4][0])

        if not ip.is_global:
            raise ValueError(
                'Запрещено обращаться к локальным и внутренним IP-адресам.'
            )


def download_yaml_from_url(url):
    """
    Загружает YAML с ограничением размера.
    Автоматические перенаправления запрещены.
    """

    validate_import_url(url)

    response = get(
        url,
        timeout=(5, 15),
        stream=True,
        allow_redirects=False,
    )

    try:
        if 300 <= response.status_code < 400:
            raise ValueError('Перенаправления URL запрещены.')

        response.raise_for_status()

        content_length = response.headers.get('Content-Length')

        if content_length:
            try:
                if int(content_length) > MAX_YAML_SIZE:
                    raise ValueError('Файл превышает ограничение 5 МБ.')
            except ValueError as exc:
                if str(exc) == 'Файл превышает ограничение 5 МБ.':
                    raise
                raise ValueError('Некорректный Content-Length.')

        chunks = []
        total_size = 0

        for chunk in response.iter_content(chunk_size=64 * 1024):
            if not chunk:
                continue

            total_size += len(chunk)

            if total_size > MAX_YAML_SIZE:
                raise ValueError('Файл превышает ограничение 5 МБ.')

            chunks.append(chunk)

        if not chunks:
            raise ValueError('Получен пустой файл.')

        return b''.join(chunks)

    finally:
        response.close()


class ParametersListView(ListAPIView):
    """GET /api/products/parameters/ — список имён параметров для фильтра."""
    permission_classes = [AllowAny]
    serializer_class = ParameterSerializer
    pagination_class = None

    def get_queryset(self):
        return Parameter.objects.all().order_by('name')

    
class PartnerUpdate(APIView):
    """
    Импорт прайса поставщика по URL YAML-файла.

    POST /api/partner/update/
    Body: {"url": "https://example.com/price.yaml"}

    Доступ: только аутентифицированные пользователи с type='shop'.
    """
    
    permission_classes = [IsAuthenticated]

    # Таймаут на загрузку внешнего файла — не висим, если поставщик отдал медленно
    FETCH_TIMEOUT = 10

    
    def post(self, request, *args, **kwargs):
        user = request.user

        if user.type != 'shop':
            return Response(
                {
                    'Status': False,
                    'Error': 'Импорт доступен только поставщикам.',
                },
                status=status.HTTP_403_FORBIDDEN,
            )

        url = request.data.get('url')

        if not url:
            return Response(
                {'Status': False, 'Error': 'Не указан url.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            content = download_yaml_from_url(url)

        except ValueError as exc:
            return Response(
                {'Status': False, 'Error': str(exc)},
                status=status.HTTP_400_BAD_REQUEST,
            )

        except RequestException:
            logger.exception(
                'Ошибка загрузки YAML для %s',
                user.email,
            )
            return Response(
                {
                    'Status': False,
                    'Error': 'Не удалось скачать файл.',
                },
                status=status.HTTP_502_BAD_GATEWAY,
            )

        try:
            stats = import_from_yaml_stream(user, content)

        except (InvalidYamlError, ImportValidationError) as exc:
            return Response(
                {'Status': False, 'Error': str(exc)},
                status=status.HTTP_400_BAD_REQUEST,
            )

        except ProductImportError as exc:
            logger.exception(
                'Ошибка импорта прайса от %s',
                user.email,
            )
            return Response(
                {'Status': False, 'Error': str(exc)},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

        return Response(
            {
                'Status': True,
                'Stats': stats.as_dict(),
            },
            status=status.HTTP_200_OK,
        )


class PartnerUpdateFileView(APIView):
    """
    POST /api/partner/upload/
    multipart/form-data, поле 'file' — YAML-прайс.
    Доступ: только shop.

    Отличается от PartnerUpdate тем, что принимает файл (multipart),
    а не URL (JSON-body). SPA грузит именно файл.
    """
    permission_classes = [IsAuthenticated]
    parser_classes = [MultiPartParser, FormParser]

    def post(self, request, *args, **kwargs):
        user = request.user

        # 1. Проверка роли
        if not hasattr(user, 'type') or user.type != 'shop':
            return Response(
                {'Status': False, 'Error': 'Импорт доступен только поставщикам.'},
                status=status.HTTP_403_FORBIDDEN,
            )

        # 2. Достаём файл
        uploaded = request.FILES.get('file')
        if not uploaded:
            return Response(
                {'Status': False, 'Error': 'Файл не передан (поле "file").'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # 3. Базовая валидация файла
        if uploaded.size > MAX_YAML_SIZE:
            return Response(
                {'Status': False, 'Error': f'Файл слишком большой (макс. {MAX_YAML_SIZE // (1024*1024)} МБ).'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if not uploaded.name.lower().endswith(('.yaml', '.yml')):
            return Response(
                {'Status': False, 'Error': 'Ожидается файл .yaml или .yml.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # 4. Импорт — тем же сервисом, что PartnerUpdate
        try:
            content = bytearray()

            for chunk in uploaded.chunks():
                content.extend(chunk)

                if len(content) > MAX_YAML_SIZE:
                    return Response(
                        {
                            'Status': False,
                            'Error': 'Файл превышает ограничение 5 МБ.',
                        },
                        status=status.HTTP_400_BAD_REQUEST,
                    )

            if not content:
                return Response(
                    {'Status': False, 'Error': 'Файл пустой.'},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            stats = import_from_yaml_stream(user, bytes(content))
        
        except (InvalidYamlError, ImportValidationError) as exc:
            return Response(
                {'Status': False, 'Error': str(exc)},
                status=status.HTTP_400_BAD_REQUEST,
            )
        except ProductImportError as exc:
            logger.exception('Ошибка импорта прайса от %s', user.email)
            return Response(
                {'Status': False, 'Error': str(exc)},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

        return Response(
            {'Status': True, 'Stats': stats.as_dict()},
            status=status.HTTP_200_OK,
        )


class ProductListView(ListAPIView):
    """
    GET /api/products/
    Query params:
      - search=iphone             — поиск по name
      - category=<id>             — фильтр по категории
      - shop=<id>                 — фильтр по магазину
      - min_price / max_price     — диапазон цены
      - ordering=name / -name
    """

    permission_classes = [AllowAny]
    serializer_class = ProductListSerializer
    filter_backends = [SearchFilter, OrderingFilter]
    search_fields = ('name', 'model')
    ordering_fields = ('name',)

    def get_queryset(self):
        qs = Product.objects.select_related('category').prefetch_related(
            'parameters__parameter',
            Prefetch('product_infos', queryset=ProductInfo.objects.select_related('shop')),
        )

        # 1. Категория
        category = self.request.query_params.get('category')
        if category:
            qs = qs.filter(category_id=category)

        # 2. Магазин
        shop = self.request.query_params.get('shop')
        if shop:
            qs = qs.filter(product_infos__shop_id=shop).distinct()

        # 3. Цена
        min_price = self.request.query_params.get('min_price')
        max_price = self.request.query_params.get('max_price')
        if min_price:
            qs = qs.filter(product_infos__price__gte=min_price).distinct()
        if max_price:
            qs = qs.filter(product_infos__price__lte=max_price).distinct()

        # 4. Характеристики
        # Формат: ?param_<имя>=<значение>
        # Пример: ?param_цвет=Черный&param_память=512GB
        # Логика: AND — товар должен иметь ВСЕ перечисленные параметры.
        for key, value in self.request.query_params.items():
            if not key.startswith('param_'):
                continue
            param_name = key[len('param_'):]
            if not param_name or not value:
                continue
            qs = qs.filter(
                parameters__parameter__name__iexact=param_name,
                parameters__value__iexact=value,
            ).distinct()

        return qs


class ProductDetailView(RetrieveAPIView):
    """GET /api/products/<id>/"""

    permission_classes = [AllowAny]
    serializer_class = ProductDetailSerializer
    queryset = Product.objects.select_related('category').prefetch_related(
        'parameters__parameter',
        Prefetch('product_infos', queryset=ProductInfo.objects.select_related('shop')),
    )