# Развёртывание Retail Supply

## 1. Область документа

Документ описывает подготовку приложения к развёртыванию и запуск
основных процессов. В переданном архиве присутствуют настройки Django,
PostgreSQL и Celery, но нет `Dockerfile`, `docker-compose.yml` и
конфигурации production reverse proxy. Поэтому контейнерный и полностью
автоматизированный production deployment не заявляется как готовая часть
репозитория.

Для пошагового локального запуска см.
[INSTALLATION.md](INSTALLATION.md).

## 2. Состав работающей системы

Для полноценной работы приложения нужны: 1. Django web process; 2.
PostgreSQL; 3. Redis; 4. Celery worker; 5. SMTP-сервер, если требуется
реальная отправка писем.

Django и Celery worker запускаются отдельно. PostgreSQL хранит
прикладные данные, Redis используется Celery как брокер и backend
результатов.

## 3. Подготовка окружения

Создай отдельное окружение для сервера и установи зависимости:

``` bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Создай `.env` и задай production-значения. Не используй тестовые
значения из `.env.example`.

Обязательные группы: - `SECRET_KEY`; - `DEBUG=False`; -
`ALLOWED_HOSTS`; - `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`,
`DB_PORT`; - `EMAIL_MODE=smtp` и SMTP-параметры, если нужна реальная
почта; - `CELERY_BROKER_URL`; - `CELERY_RESULT_BACKEND`.

В SMTP-режиме обязательны `EMAIL_HOST_USER` и `EMAIL_HOST_PASSWORD`.

## 4. Подготовка PostgreSQL

Создай отдельную базу и отдельного пользователя приложения с минимально
необходимыми правами. Не используй суперпользователя PostgreSQL для
подключения Django.

После настройки подключения:

``` bash
python manage.py migrate
python manage.py check --deploy
```

`check --deploy` помогает выявить часть небезопасных настроек Django.
Все предупреждения необходимо оценить до публикации сервиса.

## 5. Статические файлы

В настройках проекта заданы:

``` python
STATIC_URL = 'static/'
STATIC_ROOT = BASE_DIR / 'static'
```

При подготовке production static files:

``` bash
python manage.py collectstatic
```

Раздачу собранных файлов должен обеспечить выбранный веб-сервер или
другая настроенная инфраструктура. Конфигурация такой раздачи в архиве
проекта не приложена.

## 6. Запуск процессов

Django:

``` bash
python manage.py runserver
```

Эта команда предназначена для разработки и не должна использоваться как
production HTTP-сервер. Для production необходимо отдельно выбрать и
настроить WSGI/ASGI-сервер и reverse proxy; соответствующие
конфигурационные файлы в текущем архиве отсутствуют.

Celery:

``` bash
celery -A config.celery:app worker --loglevel=info
```

Redis должен быть доступен worker по `CELERY_BROKER_URL`.

Для постоянной эксплуатации процессов рекомендуется настроить менеджер
служб операционной системы и автоматический перезапуск после сбоев.
Unit-файлы в текущем репозитории не представлены.

## 7. Безопасность перед публикацией

-   `DEBUG=False`;
-   `SECRET_KEY` уникален и хранится вне Git;
-   `ALLOWED_HOSTS` содержит только реальные домены;
-   PostgreSQL не открыт всему Интернету;
-   Redis не открыт всему Интернету;
-   SMTP использует пароль приложения;
-   HTTPS настроен на внешнем веб-сервере;
-   настроено резервное копирование PostgreSQL;
-   логи не содержат пароли, токены и персональные секреты;
-   зависимости обновляются и проверяются на уязвимости.

## 8. Проверки после запуска

``` bash
python manage.py check
python manage.py showmigrations
python manage.py test
```

Дополнительно: - проверь доступность главной страницы и `/admin/`; -
проверь авторизацию и основные API-сценарии; - проверь импорт прайса; -
проверь постановку и выполнение Celery-задач; - проверь доставку
тестового письма; - проверь логи Django, Celery, PostgreSQL и Redis.

## 9. Что не входит в текущую конфигурацию

По переданному архиву нельзя подтвердить наличие: - Dockerfile и Docker
Compose; - production WSGI/ASGI process manager; - reverse proxy
конфигурации; - TLS-сертификатов; - CI/CD pipeline; - автоматического
резервного копирования.

Эти элементы должны быть подготовлены отдельно, если проект
разворачивается в публичной production-среде.
