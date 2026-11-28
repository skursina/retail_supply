# Установка и локальный запуск

## 1. Предварительные требования

Необходимы: - Git; - Python, совместимый с `requirements.txt`; -
PostgreSQL; - Redis (для фоновых задач Celery).

В проекте используется PostgreSQL backend. SQLite не является
конфигурацией по умолчанию.

## 2. Получение исходного кода

``` bash
git clone https://github.com/skursina/retail_supply.git
cd retail_supply
```

## 3. Виртуальное окружение

Linux / macOS:

``` bash
python3 -m venv .venv
source .venv/bin/activate
```

Windows PowerShell:

``` powershell
py -m venv .venv
.venv\Scripts\Activate.ps1
```

Установи зависимости:

``` bash
python -m pip install --upgrade pip
pip install -r requirements.txt
```

Для Coverage.py:

``` bash
pip install coverage
```

## 4. Создание `.env`

Linux / macOS:

``` bash
cp .env.example .env
```

Windows PowerShell:

``` powershell
Copy-Item .env.example .env
```

Открой `.env` и замени демонстрационные значения. Минимально необходим
`SECRET_KEY` и параметры доступа к PostgreSQL.

### Django

``` dotenv
DEBUG=True
ALLOWED_HOSTS=127.0.0.1,localhost
SECRET_KEY=replace-with-a-long-random-secret
```

### PostgreSQL

``` dotenv
DB_NAME=retail_db
DB_USER=retail_admin
DB_PASSWORD=replace-this-password
DB_HOST=127.0.0.1
DB_PORT=5432
```

Создай базу и пользователя с соответствующими параметрами. Пароль в
`.env` должен совпадать с паролем пользователя БД.

### Email для разработки

``` dotenv
EMAIL_MODE=console
DEFAULT_FROM_EMAIL=noreply@localhost
```

В console-режиме письма выводятся в консоль, где выполняется
Celery-задача.

### Celery

``` dotenv
CELERY_BROKER_URL=redis://127.0.0.1:6379/0
CELERY_RESULT_BACKEND=redis://127.0.0.1:6379/0
```

## 5. Подготовка базы

Убедись, что PostgreSQL запущен. Примени миграции:

``` bash
python manage.py migrate
```

Создай администратора:

``` bash
python manage.py createsuperuser
```

Проверь конфигурацию:

``` bash
python manage.py check
```

## 6. Запуск Redis

Запусти Redis способом, предусмотренным для своей ОС. Убедись, что он
доступен по адресу из `CELERY_BROKER_URL`.

Обычно локальный Redis URL выглядит так:

``` text
redis://127.0.0.1:6379/0
```

## 7. Запуск Django

В первом терминале:

``` bash
python manage.py runserver
```

Открой: - `http://127.0.0.1:8000/`; - `http://127.0.0.1:8000/admin/`.

## 8. Запуск Celery worker

Во втором терминале, с активированным виртуальным окружением и из корня
проекта:

``` bash
celery -A config.celery:app worker --loglevel=info
```

Worker должен оставаться запущенным, пока требуется обработка фоновых
писем.

## 9. Проверка импорта тестового прайса

Создай пользователя-поставщика через API или Django Admin. У
пользователя должен быть `type=shop`.

Затем запусти:

``` bash
python manage.py import_products test_data/shop_1.yaml --email supplier@example.com
```

Укажи реальный email созданного поставщика.

## 10. Проверка тестов

``` bash
python manage.py test
```

Для отчёта покрытия:

``` bash
coverage erase
coverage run manage.py test
coverage report -m
coverage html
```

## 11. Частые проблемы

### Не задан SECRET_KEY

Проверь, что `.env` существует в корне проекта и содержит непустой
`SECRET_KEY`.

### Ошибка подключения к PostgreSQL

Проверь, что сервер запущен, база и пользователь созданы, а `DB_HOST`,
`DB_PORT`, `DB_NAME`, `DB_USER`, `DB_PASSWORD` совпадают с настройками
PostgreSQL.

### Ошибка подключения к Redis

Проверь Redis и URL `CELERY_BROKER_URL`.

### Письма не отправляются

Для локальной разработки используй `EMAIL_MODE=console`. Для SMTP
проверь учётные данные, порт, SSL и доступность SMTP-сервера.

### Celery-задачи не выполняются

Убедись, что worker запущен в отдельном терминале с тем же виртуальным
окружением и настройками `.env`.

## 12. Важное замечание

Эта инструкция описывает локальный запуск. Для production дополнительно
требуются отдельная конфигурация веб-сервера, HTTPS, управление
секретами, резервное копирование БД, мониторинг процессов и безопасные
настройки Django.
