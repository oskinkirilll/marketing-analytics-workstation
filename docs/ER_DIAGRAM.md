# ER-диаграмма базы данных АРМ маркетолога

Диаграмма отражает логическую структуру базы данных прототипа. Обозначения:
- `PK` — первичный ключ;
- `FK` — внешний ключ;
- `UK` — уникальное ограничение.

```mermaid
erDiagram
    ROLES ||--o{ USERS : "назначается"
    USERS ||--o{ MARKETING_REPORTS : "формирует"
    USERS ||--o{ AUDIT_LOGS : "выполняет действия"

    CHANNELS ||--o{ CAMPAIGNS : "используется"
    CAMPAIGNS ||--o{ CAMPAIGN_METRICS : "имеет показатели"
    CAMPAIGNS ||--o{ LEADS : "привлекает"
    CAMPAIGNS ||--o{ SALES : "атрибутирует"
    CAMPAIGNS ||--o{ INTERACTIONS : "связывается с"

    CLIENTS ||--o{ LEADS : "оставляет"
    CLIENTS ||--o{ SALES : "совершает"
    CLIENTS ||--o{ INTERACTIONS : "участвует"
    CLIENTS ||--o{ CLIENT_SEGMENTS : "входит в"
    CUSTOMER_SEGMENTS ||--o{ CLIENT_SEGMENTS : "содержит"

    CHANNELS ||--o{ INTERACTIONS : "канал контакта"
    SALES ||--o{ SALE_ITEMS : "состоит из"
    PRODUCTS ||--o{ SALE_ITEMS : "включается в"

    ROLES {
        int id PK
        varchar name UK
        varchar description
    }
    USERS {
        int id PK
        varchar username UK
        varchar full_name
        varchar email
        varchar password_hash
        bool is_active
        int role_id FK
        timestamptz created_at
    }
    CLIENTS {
        int id PK
        varchar name
        varchar company
        varchar email
        varchar phone
        varchar source
        varchar status
        timestamptz created_at
    }
    PRODUCTS {
        int id PK
        varchar name
        varchar category
        numeric price
        bool is_active
    }
    CHANNELS {
        int id PK
        varchar name UK
        varchar channel_type
        text description
    }
    CAMPAIGNS {
        int id PK
        varchar name
        int channel_id FK
        date start_date
        date end_date
        numeric budget
        varchar status
    }
    CAMPAIGN_METRICS {
        int id PK
        int campaign_id FK
        date metric_date
        int impressions
        int clicks
        numeric spend
        int conversions
        numeric revenue
    }
    LEADS {
        int id PK
        int client_id FK
        int campaign_id FK
        varchar status
        varchar source
        timestamptz created_at
    }
    SALES {
        int id PK
        int client_id FK
        int campaign_id FK
        date sale_date
        numeric amount
        varchar status
    }
    SALE_ITEMS {
        int id PK
        int sale_id FK
        int product_id FK
        int quantity
        numeric unit_price
    }
    CUSTOMER_SEGMENTS {
        int id PK
        varchar name UK
        text description
        timestamptz created_at
    }
    CLIENT_SEGMENTS {
        int id PK
        int client_id FK
        int segment_id FK
    }
    INTERACTIONS {
        int id PK
        int client_id FK
        int channel_id FK
        int campaign_id FK
        varchar interaction_type
        timestamptz occurred_at
        text details
    }
    MARKETING_REPORTS {
        int id PK
        varchar title
        varchar report_type
        varchar file_path
        int created_by FK
        timestamptz created_at
    }
    AUDIT_LOGS {
        int id PK
        int user_id FK
        varchar action
        varchar entity
        int entity_id
        timestamptz created_at
    }
```

## Кардинальности и смысл связей

1. Одна роль может быть назначена нескольким пользователям; один пользователь имеет одну роль.
2. Один канал может использоваться в нескольких рекламных кампаниях.
3. У одной кампании может быть много записей дневной статистики, лидов, продаж и связанных взаимодействий.
4. Один клиент может иметь несколько обращений, продаж и записей о взаимодействиях.
5. Клиент может относиться к нескольким сегментам, а сегмент может включать нескольких клиентов. Связующая таблица `client_segments` реализует связь многие-ко-многим.
6. Одна продажа может включать несколько товарных позиций. Таблица `sale_items` связывает продажи с товарами и услугами.
7. Пользователь может сформировать несколько отчётов и создать множество записей в журнале действий.

## Примечание по показателям

CTR, CPC, CPL, CPA, CR и ROMI не сохраняются как исходные факты в таблицах. Они рассчитываются сервисным слоем на основании показов, кликов, расходов, лидов, конверсий и выручки. Это позволяет пересчитать показатели при изменении фильтра по периоду, кампании или каналу.
