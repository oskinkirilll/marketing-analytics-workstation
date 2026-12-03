"""Страницы для работы со справочниками и операционными данными."""
from app.models import Client, Campaign, CampaignMetric, Lead, Sale, Product, Channel, CustomerSegment, User
from app.ui.pages.common import TablePage, FieldSpec


class ClientsPage(TablePage):
    page_title = "Клиенты"
    model = Client
    columns = [("ID", "id"), ("Имя", "name"), ("Компания", "company"), ("Email", "email"), ("Телефон", "phone"), ("Источник", "source"), ("Статус", "status"), ("Создан", "created_at")]
    fields = [
        FieldSpec("name", "Имя клиента", required=True),
        FieldSpec("company", "Компания"),
        FieldSpec("email", "Электронная почта", "email"),
        FieldSpec("phone", "Телефон"),
        FieldSpec("source", "Источник привлечения", default="Не указан"),
        FieldSpec("status", "Статус", "status", default=["Новый", "Квалифицирован", "Постоянный", "Неактивный"]),
    ]


class CampaignsPage(TablePage):
    page_title = "Рекламные кампании"
    model = Campaign
    columns = [("ID", "id"), ("Название", "name"), ("ID канала", "channel_id"), ("Дата начала", "start_date"), ("Дата окончания", "end_date"), ("Бюджет", "budget"), ("Статус", "status")]
    fields = [
        FieldSpec("name", "Название кампании", required=True),
        FieldSpec("channel_id", "ID канала (необязательно)", "integer", default=0),
        FieldSpec("start_date", "Дата начала", "date"),
        FieldSpec("end_date", "Дата окончания", "date"),
        FieldSpec("budget", "Бюджет", "number", default=0),
        FieldSpec("status", "Статус", "status", default=["Запланирована", "Активна", "Приостановлена", "Завершена"]),
    ]

    def add_record(self) -> None:
        super().add_record()


class LeadsPage(TablePage):
    page_title = "Лиды"
    model = Lead
    columns = [("ID", "id"), ("ID клиента", "client_id"), ("ID кампании", "campaign_id"), ("Статус", "status"), ("Источник", "source"), ("Дата создания", "created_at")]
    fields = [
        FieldSpec("client_id", "ID клиента", "integer", default=0),
        FieldSpec("campaign_id", "ID кампании", "integer", default=0),
        FieldSpec("status", "Статус", "status", default=["Новый", "В работе", "Квалифицирован", "Закрыт"]),
        FieldSpec("source", "Источник", default="Не указан"),
    ]


class SalesPage(TablePage):
    page_title = "Продажи"
    model = Sale
    columns = [("ID", "id"), ("ID клиента", "client_id"), ("ID кампании", "campaign_id"), ("Дата", "sale_date"), ("Сумма", "amount"), ("Статус", "status")]
    fields = [
        FieldSpec("client_id", "ID клиента", "integer", default=0),
        FieldSpec("campaign_id", "ID кампании", "integer", default=0),
        FieldSpec("sale_date", "Дата продажи", "date"),
        FieldSpec("amount", "Сумма", "number", default=0),
        FieldSpec("status", "Статус", "status", default=["Оплачена", "Ожидает оплаты", "Возврат"]),
    ]


class ProductsPage(TablePage):
    page_title = "Товары и услуги"
    model = Product
    columns = [("ID", "id"), ("Наименование", "name"), ("Категория", "category"), ("Цена", "price"), ("Активен", "is_active")]
    fields = [FieldSpec("name", "Наименование", required=True), FieldSpec("category", "Категория"), FieldSpec("price", "Цена", "number", default=0)]


class ChannelsPage(TablePage):
    page_title = "Маркетинговые каналы"
    model = Channel
    columns = [("ID", "id"), ("Название", "name"), ("Тип", "channel_type"), ("Описание", "description")]
    fields = [FieldSpec("name", "Название канала", required=True), FieldSpec("channel_type", "Тип канала", default="Онлайн"), FieldSpec("description", "Описание")]


class SegmentsPage(TablePage):
    page_title = "Сегменты аудитории"
    model = CustomerSegment
    columns = [("ID", "id"), ("Название", "Сегмент"), ("Описание", "Описание")]
    fields = [FieldSpec("name", "Название сегмента", required=True), FieldSpec("description", "Описание")]


class UsersPage(TablePage):
    page_title = "Пользователи"
    model = User
    columns = [("ID", "id"), ("Логин", "username"), ("ФИО", "full_name"), ("Email", "email"), ("Активен", "is_active"), ("Роль ID", "role_id")]
    fields = []

    def __init__(self, session_factory, user, parent=None):
        super().__init__(session_factory, user, parent)
        if self.role_name != "Администратор":
            self.add_button.setEnabled(False)
            self.delete_button.setEnabled(False)
            self.note.setText("Раздел доступен только администратору системы для просмотра и управления учётными записями.")


class CampaignMetricsPage(TablePage):
    page_title = "Показатели кампаний"
    model = CampaignMetric
    columns = [("ID", "id"), ("ID кампании", "campaign_id"), ("Дата", "metric_date"), ("Показы", "impressions"), ("Клики", "clicks"), ("Расходы", "spend"), ("Конверсии", "conversions"), ("Выручка", "revenue")]
    fields = [
        FieldSpec("campaign_id", "ID кампании", "integer", required=True),
        FieldSpec("metric_date", "Дата показателей", "date"),
        FieldSpec("impressions", "Показы", "integer", default=0),
        FieldSpec("clicks", "Клики", "integer", default=0),
        FieldSpec("spend", "Расходы", "number", default=0),
        FieldSpec("conversions", "Конверсии", "integer", default=0),
        FieldSpec("revenue", "Выручка", "number", default=0),
    ]
