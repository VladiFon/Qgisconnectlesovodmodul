"""
Окно настроек плагина — устроено как окно «Параметры» QGIS: слева список разделов со значками,
справа страница выбранного раздела: заголовок, пояснение, поля. Ни один параметр не хранится в коде
плагина — только в настройках QGIS текущего пользователя.
"""

import os

from qgis.PyQt.QtCore import QSize, Qt
from qgis.PyQt.QtGui import QIcon
from qgis.PyQt.QtWidgets import (
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QSpinBox,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

try:  # родные виджеты QGIS (есть не во всех версиях — тогда обычные)
    from qgis.core import QgsApplication
except ImportError:  # pragma: no cover
    QgsApplication = None
try:
    from qgis.gui import QgsPasswordLineEdit
except ImportError:  # pragma: no cover
    QgsPasswordLineEdit = None

from . import settings

_STIL = """
#LesovodNastroyki QListWidget { border: 0; border-right: 1px solid palette(mid); background: palette(window); outline: 0; }
#LesovodNastroyki QListWidget::item { padding: 8px 10px; border-radius: 3px; margin: 1px 4px; }
#LesovodNastroyki QListWidget::item:selected { background: palette(highlight); color: palette(highlighted-text); }
#LesovodNastroyki QListWidget::item:hover:!selected { background: palette(midlight); }
#LesovodStranitsaZagolovok { font-size: 13pt; font-weight: bold; }
#LesovodStranitsaOpisanie { color: palette(window-text); }
#LesovodStranitsaPodskazka { color: palette(dark); font-size: 8pt; }
"""


def _znachok(nazvanie, zapasnoy=""):
    """Значок: из набора значков QGIS, иначе — из папки icons плагина, иначе пустой."""
    if QgsApplication is not None and nazvanie:
        icon = QgsApplication.getThemeIcon(nazvanie)
        if not icon.isNull():
            return icon
    path = os.path.join(os.path.dirname(__file__), "icons", zapasnoy)
    return QIcon(path) if zapasnoy and os.path.exists(path) else QIcon()


def _parol(tekst):
    """Поле пароля с кнопкой «показать» (родное поле QGIS, а где его нет — обычное с галочкой)."""
    if QgsPasswordLineEdit is not None:
        pole = QgsPasswordLineEdit()
        pole.setText(tekst)
        return pole, pole, None
    pole = QLineEdit(tekst)
    pole.setEchoMode(QLineEdit.Password)
    galka = QCheckBox("Показать")
    galka.toggled.connect(lambda on: pole.setEchoMode(QLineEdit.Normal if on else QLineEdit.Password))
    return pole, pole, galka


class _Stranitsa(QWidget):
    """Страница раздела: заголовок, пояснение, форма."""

    def __init__(self, zagolovok, opisanie):
        super().__init__()
        outer = QVBoxLayout(self)
        outer.setContentsMargins(16, 12, 16, 12)
        outer.setSpacing(8)
        title = QLabel(zagolovok)
        title.setObjectName("LesovodStranitsaZagolovok")
        text = QLabel(opisanie)
        text.setObjectName("LesovodStranitsaOpisanie")
        text.setWordWrap(True)
        line = QFrame()
        line.setFrameShape(QFrame.HLine)
        line.setFrameShadow(QFrame.Sunken)
        self.forma = QFormLayout()
        self.forma.setLabelAlignment(Qt.AlignLeft)
        self.forma.setFieldGrowthPolicy(QFormLayout.ExpandingFieldsGrow)
        self.forma.setHorizontalSpacing(14)
        self.forma.setVerticalSpacing(8)
        outer.addWidget(title)
        outer.addWidget(text)
        outer.addWidget(line)
        outer.addLayout(self.forma)
        outer.addStretch(1)

    def dobavit(self, podpis, pole, galka=None, podskazka=""):
        if galka is not None:
            ryad = QHBoxLayout()
            ryad.setContentsMargins(0, 0, 0, 0)
            ryad.addWidget(pole, 1)
            ryad.addWidget(galka)
            pole_ili_ryad = ryad
        else:
            pole_ili_ryad = pole
        if podskazka:
            kolonka = QVBoxLayout()
            kolonka.setContentsMargins(0, 0, 0, 0)
            kolonka.setSpacing(2)
            if isinstance(pole_ili_ryad, QHBoxLayout):
                kolonka.addLayout(pole_ili_ryad)
            else:
                kolonka.addWidget(pole_ili_ryad)
            hint = QLabel(podskazka)
            hint.setObjectName("LesovodStranitsaPodskazka")
            hint.setWordWrap(True)
            kolonka.addWidget(hint)
            self.forma.addRow(podpis, kolonka)
        else:
            self.forma.addRow(podpis, pole_ili_ryad)


class LesovodBridgeSettingsDialog(QDialog):
    """Настройки плагина: подключение к базе ГИСлесхоз (только чтение)
    и подключение к серверу «Лесовод»."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("LesovodNastroyki")
        self.setWindowTitle("Лесовод-мост — настройки")
        self.setWindowIcon(_znachok("", "../icon.svg"))
        self.setStyleSheet(_STIL)
        self.resize(720, 460)

        values = settings.load()

        # --- страница «База ГИСлесхоз» ------------------------------------------------
        baza = _Stranitsa(
            "База ГИСлесхоз",
            "Только чтение: плагин ничего не меняет в базе ГИСлесхоз. Те же пять значений, что и в самом "
            "ГИСлесхоз: шестерёнка → «База данных». Нужны для публикации лесосек и выгрузки в shp.")
        self.db_host = QLineEdit(values["db_host"])
        self.db_port = QSpinBox()
        self.db_port.setRange(1, 65535)
        self.db_port.setValue(int(values["db_port"] or 5432))
        self.db_name = QLineEdit(values["db_name"])
        self.db_user = QLineEdit(values["db_user"])
        self.db_password, parol_pole, parol_galka = _parol(values["db_password"])
        baza.dobavit("Адрес соединения (host):", self.db_host)
        baza.dobavit("Порт:", self.db_port)
        baza.dobavit("Имя базы данных:", self.db_name)
        baza.dobavit("Имя пользователя:", self.db_user)
        baza.dobavit("Пароль:", parol_pole, parol_galka)

        # --- страница «Сервер Лесовод» ------------------------------------------------
        server = _Stranitsa(
            "Сервер «Лесовод»",
            "Куда плагин отправляет лесосеки, границы кварталов и выделов, и откуда берёт слои "
            "(делянки, культуры, склады ЕГАИС, метки и обмеры).")
        self.lesovod_base_url = QLineEdit(values["lesovod_base_url"])
        self.lesovod_base_url.setPlaceholderText("https://…")
        self.lesovod_token, token_pole, token_galka = _parol(values["lesovod_token"])
        self.lesnichestvo_num = QLineEdit(values["lesnichestvo_num"])
        self.lesnichestvo_num.setPlaceholderText("необязательно")
        self.source_epsg = QLineEdit(values.get("source_epsg", ""))
        self.source_epsg.setPlaceholderText("необязательно, например 32635")
        server.dobavit("Адрес сервера:", self.lesovod_base_url)
        server.dobavit("Токен (Bearer):", token_pole, token_galka,
                       "Вводится вручную и хранится только в настройках QGIS этого компьютера.")
        server.dobavit("Номер лесничества:", self.lesnichestvo_num,
                       podskazka="Если пусто — берётся из поля лесничества в таблице area.")
        server.dobavit("EPSG базы ГИСлесхоз:", self.source_epsg,
                       podskazka="Нужен, только если координаты в базе в метрах.")

        # --- сборка: список слева, страницы справа -----------------------------------
        self.spisok = QListWidget()
        self.spisok.setFixedWidth(215)
        self.spisok.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.spisok.setTextElideMode(Qt.ElideRight)
        self.spisok.setIconSize(QSize(24, 24))
        self.stranitsy = QStackedWidget()
        for nazvanie, znachok, stranitsa in (
            ("База ГИСлесхоз", _znachok("/mIconPostgis.svg", "granicy.svg"), baza),
            ("Сервер «Лесовод»", _znachok("", "publish.svg"), server),
        ):
            self.spisok.addItem(QListWidgetItem(znachok, nazvanie))
            self.stranitsy.addWidget(stranitsa)
        self.spisok.currentRowChanged.connect(self.stranitsy.setCurrentIndex)
        self.spisok.setCurrentRow(0)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)

        telo = QHBoxLayout()
        telo.setContentsMargins(0, 0, 0, 0)
        telo.setSpacing(0)
        telo.addWidget(self.spisok)
        telo.addWidget(self.stranitsy, 1)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 8)
        layout.setSpacing(6)
        layout.addLayout(telo, 1)
        niz = QHBoxLayout()
        niz.setContentsMargins(12, 0, 12, 0)
        niz.addWidget(buttons)
        layout.addLayout(niz)

    def save(self):
        settings.save({
            "db_host": self.db_host.text().strip(),
            "db_port": str(self.db_port.value()),
            "db_name": self.db_name.text().strip(),
            "db_user": self.db_user.text().strip(),
            "db_password": self.db_password.text(),
            "lesovod_base_url": self.lesovod_base_url.text().strip().rstrip("/"),
            "lesovod_token": self.lesovod_token.text().strip(),
            "lesnichestvo_num": self.lesnichestvo_num.text().strip(),
            "source_epsg": self.source_epsg.text().strip(),
        })
