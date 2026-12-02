"""Главное окно приложения и навигация между формами."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QMainWindow, QWidget, QHBoxLayout, QVBoxLayout, QPushButton, QLabel, QStackedWidget, QMessageBox

from app.database import get_session
from app.ui.pages.dashboard import DashboardPage
from app.ui.pages.data_pages import (
    ClientsPage, CampaignsPage, CampaignMetricsPage, LeadsPage, SalesPage, ProductsPage,
    ChannelsPage, SegmentsPage, UsersPage,
)
from app.ui.pages.analytics_page import AnalyticsPage
from app.ui.pages.import_page import ImportPage
from app.ui.pages.segmentation_page import SegmentationPage
from app.ui.pages.reports_page import ReportsPage
from app.ui.pages.admin_pages import SettingsPage, HelpPage


class MainWindow(QMainWindow):
    def __init__(self, user):
        super().__init__()
        self.user = user
        self.setWindowTitle("АРМ маркетолога — аналитический модуль")
        self.resize(1420, 850)
        self.setMinimumSize(1100, 700)
        central = QWidget()
        self.setCentralWidget(central)
        root = QHBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        sidebar = QWidget()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(245)
        side_layout = QVBoxLayout(sidebar)
        side_layout.setContentsMargins(16, 20, 16, 16)
        brand = QLabel("АРМ\nМАРКЕТОЛОГА")
        brand.setObjectName("brandLabel")
        side_layout.addWidget(brand)
        user_label = QLabel(f"{user.full_name}\n{user.role.name if user.role else ''}")
        user_label.setObjectName("sidebarUser")
        user_label.setWordWrap(True)
        side_layout.addWidget(user_label)
        side_layout.addSpacing(12)

        self.stack = QStackedWidget()
        self.pages: dict[str, QWidget] = {}
        self.nav_buttons: dict[str, QPushButton] = {}
        page_specs = [
            ("Главная", DashboardPage),
            ("Клиенты", ClientsPage),
            ("Кампании", CampaignsPage),
            ("Показатели кампаний", CampaignMetricsPage),
            ("Импорт данных", ImportPage),
            ("Лиды", LeadsPage),
            ("Продажи", SalesPage),
            ("Товары и услуги", ProductsPage),
            ("Каналы", ChannelsPage),
            ("Сегменты", SegmentsPage),
            ("Аналитика", AnalyticsPage),
            ("Сегментация клиентов", SegmentationPage),
            ("Отчёты", ReportsPage),
        ]
        if user.role and user.role.name == "Администратор":
            page_specs.append(("Пользователи", UsersPage))
        page_specs.extend([("Настройки", SettingsPage), ("Справка", HelpPage)])

        for title, page_class in page_specs:
            page = page_class(get_session, user)
            self.pages[title] = page
            self.stack.addWidget(page)
            button = QPushButton(title)
            button.setObjectName("navButton")
            button.setCheckable(True)
            button.clicked.connect(lambda checked=False, name=title: self.open_page(name))
            self.nav_buttons[title] = button
            side_layout.addWidget(button)
        side_layout.addStretch(1)
        logout = QPushButton("Выйти из системы")
        logout.setObjectName("logoutButton")
        logout.clicked.connect(self.close)
        side_layout.addWidget(logout)

        content = QWidget()
        content.setObjectName("contentArea")
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(24, 20, 24, 20)
        content_layout.addWidget(self.stack)
        root.addWidget(sidebar)
        root.addWidget(content, 1)
        self.setStyleSheet(self._stylesheet())
        self.open_page("Главная")

    def open_page(self, title: str) -> None:
        page = self.pages[title]
        self.stack.setCurrentWidget(page)
        for name, button in self.nav_buttons.items():
            button.setChecked(name == title)
        if hasattr(page, "refresh"):
            page.refresh()

    @staticmethod
    def _stylesheet() -> str:
        return """
        QWidget { font-family: 'Segoe UI'; font-size: 10pt; color: #24352d; }
        QMainWindow, #contentArea { background: #f4f3ec; }
        #sidebar { background: #183d31; }
        #brandLabel { color: #f5edda; font-size: 19pt; font-weight: 800; letter-spacing: 1px; padding: 4px 2px 14px 2px; }
        #sidebarUser { color: #d7e2d9; padding: 10px 2px; border-top: 1px solid #416455; border-bottom: 1px solid #416455; }
        QPushButton#navButton { color: #e9eee9; background: transparent; border: 0; border-radius: 7px; text-align: left; padding: 10px 12px; }
        QPushButton#navButton:hover { background: #2b5948; }
        QPushButton#navButton:checked { color: #183d31; background: #e6d5a7; font-weight: 700; }
        QPushButton#logoutButton { color: #f4e8d2; background: #315b4a; border: 0; border-radius: 7px; padding: 10px; }
        QPushButton#logoutButton:hover { background: #446e5c; }
        QLabel#pageHeading { font-size: 22pt; font-weight: 700; color: #183d31; padding-bottom: 4px; }
        QLabel#mutedNote { color: #6e7b73; }
        QFrame#metricCard, QFrame#helpCard { background: #ffffff; border: 1px solid #e3e5dc; border-radius: 11px; padding: 8px; }
        QLabel#metricTitle { color: #718078; font-size: 9pt; }
        QLabel#metricValue { color: #183d31; font-size: 20pt; font-weight: 700; }
        QLabel#infoPanel { background: #e9eee6; border-left: 4px solid #b69b5b; padding: 14px; border-radius: 5px; }
        QLabel#helpHeading { color: #183d31; font-size: 12pt; font-weight: 700; }
        QLabel#loginTitle { color: #183d31; font-size: 18pt; font-weight: 800; padding: 5px 0; }
        QPushButton { background: #234b3a; color: white; border: none; border-radius: 6px; padding: 8px 14px; }
        QPushButton:hover { background: #32624c; }
        QPushButton:disabled { background: #aeb8b1; color: #edf0ed; }
        QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox, QDateEdit { background: white; border: 1px solid #cbd4cc; border-radius: 5px; padding: 6px; }
        QTableWidget { background: white; alternate-background-color: #f3f6f2; border: 1px solid #d9e0d9; gridline-color: #e4e9e4; selection-background-color: #dce8dd; }
        QHeaderView::section { background: #e7ece5; color: #294537; font-weight: 700; border: none; padding: 8px; }
        """
