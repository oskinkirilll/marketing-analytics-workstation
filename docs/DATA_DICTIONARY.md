# Словарь данных

Типы указаны в терминах PostgreSQL. Все поля `id` — целочисленные первичные ключи, если не указано иное.

| Таблица | Поле | Тип | Ограничения и назначение |
|---|---|---|---|
| roles | id | INTEGER | PK, идентификатор роли |
| roles | name | VARCHAR(40) | UK, название роли |
| roles | description | VARCHAR(255) | Описание разрешений |
| users | id | INTEGER | PK |
| users | username | VARCHAR(60) | UK, логин |
| users | full_name | VARCHAR(160) | ФИО пользователя |
| users | email | VARCHAR(160) | Контактный адрес |
| users | password_hash | VARCHAR(255) | Хэш пароля, не исходный пароль |
| users | is_active | BOOLEAN | Признак активности учётной записи |
| users | role_id | INTEGER | FK → roles.id |
| users | created_at | TIMESTAMPTZ | Дата и время создания |
| clients | id | INTEGER | PK |
| clients | name | VARCHAR(160) | Имя контактного лица или название клиента |
| clients | company | VARCHAR(160) | Компания клиента |
| clients | email | VARCHAR(160) | Электронная почта |
| clients | phone | VARCHAR(40) | Телефон |
| clients | source | VARCHAR(80) | Источник привлечения, сохраняемый как текст для совместимости с импортом |
| clients | status | VARCHAR(40) | Текущий статус клиента |
| clients | created_at | TIMESTAMPTZ | Дата добавления клиента |
| products | id | INTEGER | PK |
| products | name | VARCHAR(160) | Название товара или услуги |
| products | category | VARCHAR(100) | Категория |
| products | price | NUMERIC(12,2) | Текущая цена, неотрицательное значение |
| products | is_active | BOOLEAN | Признак доступности позиции |
| channels | id | INTEGER | PK |
| channels | name | VARCHAR(100) | UK, название канала |
| channels | channel_type | VARCHAR(60) | Тип канала продвижения |
| channels | description | TEXT | Дополнительное описание |
| campaigns | id | INTEGER | PK |
| campaigns | name | VARCHAR(160) | Название кампании |
| campaigns | channel_id | INTEGER | FK → channels.id, может быть NULL |
| campaigns | start_date | DATE | Начало кампании |
| campaigns | end_date | DATE | Окончание кампании, не ранее start_date |
| campaigns | budget | NUMERIC(14,2) | Плановый бюджет, неотрицательный |
| campaigns | status | VARCHAR(40) | Статус кампании |
| campaign_metrics | id | INTEGER | PK |
| campaign_metrics | campaign_id | INTEGER | FK → campaigns.id |
| campaign_metrics | metric_date | DATE | Дата агрегированных показателей |
| campaign_metrics | impressions | INTEGER | Количество показов, >= 0 |
| campaign_metrics | clicks | INTEGER | Количество кликов, >= 0 и <= impressions |
| campaign_metrics | spend | NUMERIC(14,2) | Расход за дату, >= 0 |
| campaign_metrics | conversions | INTEGER | Количество конверсий, >= 0 |
| campaign_metrics | revenue | NUMERIC(14,2) | Выручка, атрибутированная кампании, >= 0 |
| leads | id | INTEGER | PK |
| leads | client_id | INTEGER | FK → clients.id, может быть NULL, если контакт ещё не идентифицирован |
| leads | campaign_id | INTEGER | FK → campaigns.id, может быть NULL |
| leads | status | VARCHAR(50) | Статус обработки обращения |
| leads | source | VARCHAR(80) | Источник поступления лида |
| leads | created_at | TIMESTAMPTZ | Дата и время регистрации |
| sales | id | INTEGER | PK |
| sales | client_id | INTEGER | FK → clients.id, может быть NULL |
| sales | campaign_id | INTEGER | FK → campaigns.id, может быть NULL |
| sales | sale_date | DATE | Дата сделки |
| sales | amount | NUMERIC(14,2) | Итоговая сумма сделки, >= 0 |
| sales | status | VARCHAR(40) | Статус оплаты/сделки |
| sale_items | id | INTEGER | PK |
| sale_items | sale_id | INTEGER | FK → sales.id |
| sale_items | product_id | INTEGER | FK → products.id |
| sale_items | quantity | INTEGER | Количество, > 0 |
| sale_items | unit_price | NUMERIC(12,2) | Цена позиции на момент сделки, >= 0 |
| customer_segments | id | INTEGER | PK |
| customer_segments | name | VARCHAR(100) | UK, название сегмента |
| customer_segments | description | TEXT | Описание критериев или смысла сегмента |
| customer_segments | created_at | TIMESTAMPTZ | Дата создания сегмента |
| client_segments | id | INTEGER | PK |
| client_segments | client_id | INTEGER | FK → clients.id |
| client_segments | segment_id | INTEGER | FK → customer_segments.id |
| interactions | id | INTEGER | PK |
| interactions | client_id | INTEGER | FK → clients.id |
| interactions | channel_id | INTEGER | FK → channels.id, может быть NULL |
| interactions | campaign_id | INTEGER | FK → campaigns.id, может быть NULL |
| interactions | interaction_type | VARCHAR(80) | Вид взаимодействия |
| interactions | occurred_at | TIMESTAMPTZ | Дата и время взаимодействия |
| interactions | details | TEXT | Комментарий или описание контакта |
| marketing_reports | id | INTEGER | PK |
| marketing_reports | title | VARCHAR(180) | Название отчёта |
| marketing_reports | report_type | VARCHAR(80) | Тип отчёта |
| marketing_reports | file_path | VARCHAR(500) | Путь к сформированному файлу |
| marketing_reports | created_by | INTEGER | FK → users.id, может быть NULL |
| marketing_reports | created_at | TIMESTAMPTZ | Дата и время формирования |
| audit_logs | id | INTEGER | PK |
| audit_logs | user_id | INTEGER | FK → users.id, может быть NULL |
| audit_logs | action | VARCHAR(100) | Выполненное действие |
| audit_logs | entity | VARCHAR(100) | Тип объекта, над которым выполнено действие |
| audit_logs | entity_id | INTEGER | Идентификатор объекта |
| audit_logs | created_at | TIMESTAMPTZ | Дата и время события |

## Принятые проектные решения

- Денежные значения представлены типом `NUMERIC`, чтобы избежать ошибок двоичной арифметики с плавающей точкой.
- Для связи между таблицами применяются внешние ключи. Поведение при удалении задано явно: для исторических данных используются `SET NULL` или `RESTRICT`, для зависимых строк — `CASCADE`.
- Дневная статистика кампании уникальна по паре `campaign_id + metric_date`, чтобы не создавать несколько агрегированных записей за один день.
- Для связки клиента и сегмента задана уникальность пары `client_id + segment_id`, исключающая дублирование одной и той же принадлежности.
- Основные поля фильтрации снабжены индексами, чтобы ускорить поиск по статусам, датам и внешним ключам.
- Расчётные KPI не дублируются в таблицах: они вычисляются запросами или аналитическими сервисами из первичных данных.
