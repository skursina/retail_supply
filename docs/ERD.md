# ER-диаграмма базы данных

Диаграмма составлена по моделям `users`, `products` и `orders` из исходного проекта.

## ER-модель

![ER-диаграмма Retail Supply](erd.svg)

## Связи и ограничения

| Связь | Тип | Комментарий |
|---|---|---|
| `User` — `Shop` | 1 : 0..1 | Магазин связан с пользователем через `OneToOneField`; FK допускает NULL |
| `User` — `Contact` | 1 : 0..N | Контакты принадлежат пользователю |
| `User` — `ConfirmEmailToken` | 1 : 0..N | Токены подтверждения email |
| `User` — `Order` | 1 : 0..N | Пользователь может иметь несколько заказов |
| `Contact` — `Order` | 1 : 0..N | Контакт заказа необязателен; при удалении контакта FK становится NULL |
| `Category` — `Shop` | N : M | Категории связываются с магазинами через автоматическую промежуточную таблицу Django |
| `Category` — `Product` | 1 : 0..N | Каждый Product относится к одной категории |
| `Product` — `ProductParameter` | 1 : 0..N | Значения характеристик товара |
| `Parameter` — `ProductParameter` | 1 : 0..N | Справочник названий характеристик |
| `Product` — `ProductInfo` | 1 : 0..N | У одного обобщённого товара могут быть предложения разных магазинов |
| `Shop` — `ProductInfo` | 1 : 0..N | Предложения принадлежат конкретному магазину |
| `Order` — `OrderItem` | 1 : 0..N | Строки заказа |
| `ProductInfo` — `OrderItem` | 1 : 0..N | Заказанная позиция ссылается на предложение; `PROTECT` запрещает удаление используемого предложения |

## Важные ограничения БД

- `ProductParameter`: уникальная пара `(product, parameter)` — `unique_product_parameter`.
- `ProductInfo`: уникальная комбинация `(product, shop, external_id)` — `unique_product_info`.
- `Order`: условная уникальность корзины по `user` при `state='basket'` — `unique_user_basket`.
- `OrderItem`: уникальная пара `(order, product_info)` — `unique_order_item`.

## Mermaid-исходник

Диаграмму можно редактировать в любом Mermaid-совместимом редакторе.

```mermaid
erDiagram
    USER ||--o| SHOP : owns
    USER ||--o{ CONTACT : has
    USER ||--o{ CONFIRM_EMAIL_TOKEN : receives
    USER ||--o{ ORDER : places
    CONTACT o|--o{ ORDER : delivery_contact
    CATEGORY }o--o{ SHOP : available_for
    CATEGORY ||--o{ PRODUCT : groups
    PRODUCT ||--o{ PRODUCT_PARAMETER : has
    PARAMETER ||--o{ PRODUCT_PARAMETER : describes
    PRODUCT ||--o{ PRODUCT_INFO : offered_as
    SHOP ||--o{ PRODUCT_INFO : sells
    ORDER ||--o{ ORDER_ITEM : contains
    PRODUCT_INFO ||--o{ ORDER_ITEM : ordered_offer
```

*Примечание:* `CATEGORY`—`SHOP` реализована через ManyToManyField; фактическая таблица связи создаётся Django автоматически.
