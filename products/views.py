import logging

from django.core.validators import URLValidator
from django.core.exceptions import ValidationError
from requests import get
from requests.exceptions import RequestException
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .services.importer import import_from_yaml_stream
from .services.exceptions import (
    InvalidYamlError, ImportValidationError, ProductImportError,
)

logger = logging.getLogger(__name__)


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

        # 1. Проверка роли
        if user.type != 'shop':
            return Response(
                {'Status': False, 'Error': 'Импорт доступен только поставщикам.'},
                status=status.HTTP_403_FORBIDDEN,
            )

        # 2. Валидация URL
        url = request.data.get('url')
        if not url:
            return Response(
                {'Status': False, 'Error': 'Не указан url.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        validator = URLValidator()
        try:
            validator(url)
        except ValidationError as exc:
            return Response(
                {'Status': False, 'Error': f'Некорректный URL: {exc.messages[0]}'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # 3. Скачиваем YAML
        try:
            response = get(url, timeout=self.FETCH_TIMEOUT)
            response.raise_for_status()
        except RequestException as exc:
            logger.warning('Ошибка загрузки YAML по URL %s: %s', url, exc)
            return Response(
                {'Status': False, 'Error': f'Не удалось скачать файл: {exc}'},
                status=status.HTTP_502_BAD_GATEWAY,
            )

        # 4. Импорт
        try:
            stats = import_from_yaml_stream(user, response.content)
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