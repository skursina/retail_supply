# Модель данных Retail Supply

## 1. Общая схема

Проект использует PostgreSQL и кастомную модель пользователя
`users.User`.

``` mermaid
erDiagram
    USER ||--o| SHOP : owns
    USER ||--o{ CONTACT : has
    USER ||--o{ CONFIRM_EMAIL_TOKEN : receives
    USER ||--o{ ORDER : places
    CATEGORY }o--o{ SHOP : available_for
    CATEGORY ||--o{ PRODUCT : groups
    PRODUCT ||--o{ PRODUCT_PARAMETER : has
    PARAMETER ||--o{ PRODUCT_PARAMETER : describes
    PRODUCT ||--o{ PRODUCT_INFO : offered_as
    SHOP ||--o{ PRODUCT_INFO : sells
    ORDER ||--o{ ORDER_ITEM : contains
    PRODUCT_INFO ||--o{ ORDER_ITEM : referenced_by
    CONTACT o|--o{ ORDER : delivery_contact

    USER {
      bigint id PK
      varchar email UK
      varchar username UK
      varchar type
      boolean is_active
      varchar company
      varchar position
    }
    SHOP {
      bigint id PK
      varchar name
      varchar url
      bigint user_id FK
      boolean state
    }
    CONTACT {
      bigint id PK
      bigint user_id FK
      varchar type
      varchar city
      varchar street
      varchar house
      varchar phone
    }
    CATEGORY {
      bigint id PK
      varchar name
    }
    PRODUCT {
      bigint id PK
      varchar name
      bigint category_id FK
      varchar model
    }
    PARAMETER {
      bigint id PK
      varchar name
    }
    PRODUCT_PARAMETER {
      bigint id PK
      bigint product_id FK
      bigint parameter_id FK
      varchar value
    }
    PRODUCT_INFO {
      bigint id PK
      bigint product_id FK
      bigint shop_id FK
      integer external_id
      integer quantity
      integer price
      integer price_rrc
    }
    ORDER {
      bigint id PK
      bigint user_id FK
      datetime dt
      varchar state
      bigint contact_id FK
    }
    ORDER_ITEM {
      bigint id PK
      bigint order_id FK
      bigint product_info_id FK
      integer quantity
      integer price_at_purchase
    }
```

## 2. Пользователи (`users`)

### User

Кастомная модель на основе `AbstractUser`.

  Поле          Тип / ограничение        Назначение
  ------------- ------------------------ ---------------------------
  `email`       EmailField, unique       Email и логин
  `username`    CharField(150), unique   Имя пользователя
  `company`     CharField(40), blank     Компания
  `position`    CharField(40), blank     Должность
  `is_active`   Boolean, default False   Активность учётной записи
  `type`        CharField(5)             `buyer` или `shop`

Также доступны стандартные поля `AbstractUser`: `first_name`,
`last_name`, `password`, `is_staff`, `is_superuser`, `last_login`,
`date_joined` и другие.

`USERNAME_FIELD = 'email'`. Пользовательский менеджер создаёт
пользователей по email. Для суперпользователя `is_active` по умолчанию
устанавливается в `True`.

### Shop

Магазин поставщика. Связан с `User` отношением OneToOne; поле `user`
допускает NULL.

  Поле      Назначение
  --------- ------------------------------------------------
  `name`    Название магазина, до 50 символов
  `url`     Необязательный URL магазина
  `user`    Связанный пользователь-поставщик
  `state`   Принимает ли магазин заказы; по умолчанию True

### Contact

Контакт пользователя с типом `address` или `phone`.

Содержит `city`, `street`, `house`, `structure`, `building`,
`apartment`, `phone`. Связан с пользователем через ForeignKey `user`.

Бизнес-ограничения одного телефонного контакта и максимум пяти адресов
реализованы в `ContactSerializer`, а не как отдельные ограничения БД.

### ConfirmEmailToken

Токен подтверждения email: - `user` --- ForeignKey к User; -
`created_at` --- дата создания; - `key` --- уникальная индексируемая
строка длиной до 64 символов.

Ключ генерируется при сохранении, если не задан.

## 3. Каталог (`products`)

### Category

Категория с полем `name` (до 40 символов) и ManyToMany-связью `shops` с
магазинами. Категория может быть общей для нескольких магазинов.

### Parameter

Справочник названий характеристик, например «Цвет» или «Память». Поле
`name` --- до 40 символов.

### Product

Обобщённый товар: - `name` --- название, до 80 символов; - `category`
--- ForeignKey к Category; - `model` --- модель, до 80 символов,
допускает пустое значение.

Поиск совпадающего товара при импорте выполняется методом
`Product.find_by_params()` по имени, категории и точному набору
параметров. Это прикладная логика, а не отдельное уникальное ограничение
БД.

### ProductParameter

Значение характеристики товара: - `product` --- ForeignKey к Product; -
`parameter` --- ForeignKey к Parameter; - `value` --- строка до 100
символов.

Ограничение БД `unique_product_parameter` запрещает дублировать один и
тот же параметр у одного товара.

### ProductInfo

Предложение конкретного магазина по обобщённому товару: - `product` ---
ForeignKey к Product; - `shop` --- ForeignKey к Shop; - `external_id`
--- внешний ID из прайса; - `quantity` --- остаток; - `price` --- цена
поставщика; - `price_rrc` --- рекомендованная розничная цена.

Ограничение `unique_product_info` задаёт уникальность комбинации
`(product, shop, external_id)`.

Один Product может иметь несколько ProductInfo от разных магазинов. В
корзине и заказе используется именно ProductInfo, потому что цена и
остаток относятся к конкретному поставщику.

## 4. Заказы (`orders`)

### Order

  -----------------------------------------------------------------------
  Поле                                Назначение
  ----------------------------------- -----------------------------------
  `user`                              Покупатель, ForeignKey к User

  `dt`                                Дата создания

  `state`                             Статус заказа

  `contact`                           Необязательный контакт доставки;
                                      при удалении контакта
                                      устанавливается NULL
  -----------------------------------------------------------------------

Статусы: - `basket` --- корзина; - `new` --- новый; - `confirmed` ---
подтверждён; - `assembled` --- собран; - `sent` --- отправлен; -
`delivered` --- доставлен; - `canceled` --- отменён.

Ограничение `unique_user_basket` гарантирует не более одной записи со
статусом `basket` на пользователя.

### OrderItem

  Поле                  Назначение
  --------------------- ----------------------------------------
  `order`               ForeignKey к Order
  `product_info`        ForeignKey к ProductInfo с `PROTECT`
  `quantity`            Количество
  `price_at_purchase`   Цена на момент покупки, nullable/blank

Ограничение `unique_order_item` запрещает дублировать одно предложение в
рамках одного заказа.

`ProductInfo` защищён от удаления, если на него ссылаются позиции
заказов (`on_delete=PROTECT`). Цена позиции корзины берётся из текущего
предложения, а для оформленного заказа --- из `price_at_purchase`.

## 5. Основные связи

-   User --- Shop: OneToOne.
-   User --- Contact: OneToMany.
-   User --- Order: OneToMany.
-   Category --- Shop: ManyToMany.
-   Category --- Product: OneToMany.
-   Product --- ProductParameter: OneToMany.
-   Parameter --- ProductParameter: OneToMany.
-   Product --- ProductInfo: OneToMany.
-   Shop --- ProductInfo: OneToMany.
-   Order --- OrderItem: OneToMany.
-   ProductInfo --- OrderItem: OneToMany.

## 6. Транзакционные правила

-   Импорт прайса выполняется в `transaction.atomic`.
-   Добавление и изменение позиций корзины выполняется в транзакциях.
-   Подтверждение заказа выполняется одной транзакцией с блокировками
    строк.
-   Изменение статуса и возврат остатков при отмене выполняются
    транзакционно.
-   Фоновые уведомления запускаются через `transaction.on_commit`, чтобы
    задача не отправлялась до фиксации изменений.

## 7. Миграции

Миграции приложений находятся в `users/migrations/`,
`products/migrations/` и `orders/migrations/`.

``` bash
python manage.py migrate
python manage.py showmigrations
```

После изменения моделей:

``` bash
python manage.py makemigrations
python manage.py migrate
```
