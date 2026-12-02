"""Диалог авторизации пользователя."""
from PySide6.QtWidgets import QDialog, QVBoxLayout, QFormLayout, QLineEdit, QPushButton, QLabel, QMessageBox
from sqlalchemy import select
from sqlalchemy.orm import joinedload

from app.database import get_session
from app.models import User
from app.security import verify_password


class LoginDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Вход в АРМ маркетолога")
        self.setMinimumWidth(360)
        self.current_user = None
        root = QVBoxLayout(self)
        title = QLabel("АРМ МАРКЕТОЛОГА")
        title.setObjectName("loginTitle")
        subtitle = QLabel("Введите учётные данные для входа в систему")
        subtitle.setObjectName("mutedNote")
        root.addWidget(title)
        root.addWidget(subtitle)
        form = QFormLayout()
        self.username = QLineEdit()
        self.username.setPlaceholderText("Логин")
        self.password = QLineEdit()
        self.password.setPlaceholderText("Пароль")
        self.password.setEchoMode(QLineEdit.EchoMode.Password)
        form.addRow("Логин", self.username)
        form.addRow("Пароль", self.password)
        root.addLayout(form)
        button = QPushButton("Войти")
        button.clicked.connect(self.authenticate)
        self.password.returnPressed.connect(self.authenticate)
        root.addWidget(button)
        hint = QLabel("Демонстрационные учётные записи указаны в README.md")
        hint.setObjectName("mutedNote")
        root.addWidget(hint)

    def authenticate(self) -> None:
        username = self.username.text().strip()
        password = self.password.text()
        if not username or not password:
            QMessageBox.warning(self, "Авторизация", "Введите логин и пароль.")
            return
        with get_session() as session:
            user = session.scalar(
                select(User).options(joinedload(User.role)).where(User.username == username, User.is_active.is_(True))
            )
            if user is None or not verify_password(password, user.password_hash):
                QMessageBox.warning(self, "Авторизация", "Неверный логин или пароль.")
                return
            self.current_user = user
        self.accept()
