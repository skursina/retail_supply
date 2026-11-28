from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from requests import get
from requests.exceptions import RequestException

from products.services.importer import import_from_yaml_stream
from products.services.exceptions import ProductImportError
from users.models import User


class Command(BaseCommand):
    help = 'Импортирует прайс поставщика из локального файла или по URL.'

    def add_arguments(self, parser):
        parser.add_argument('source', help='Путь к YAML-файлу или URL')
        parser.add_argument('--email', required=True,
                            help='Email пользователя-поставщика')

    def handle(self, *args, **options):
        source = options['source']
        email = options['email']

        try:
            user = User.objects.get(email=email, type='shop')
        except User.DoesNotExist:
            raise CommandError(f'Нет поставщика с email={email}')

        if source.startswith(('http://', 'https://')):
            try:
                response = get(source, timeout=(5, 20))
                response.raise_for_status()
                stream = response.content
            except RequestException as exc:
                raise CommandError(f'Не удалось скачать {source}: {exc}')
        else:
            path = Path(source)
            if not path.exists():
                raise CommandError(f'Файл не найден: {source}')
            stream = path.read_bytes()

        try:
            stats = import_from_yaml_stream(user, stream)
        except ProductImportError as exc:
            raise CommandError(f'Импорт упал: {exc}')

        self.stdout.write(self.style.SUCCESS(
            f'Импорт завершён: {stats.as_dict()}'
        ))