"""
Панель «Лесовод» (0.19.0): все функции плагина в одном месте, по разделам, в стиле самого QGIS.

Что в панели, сверху вниз — как в родной панели «Слои» QGIS:
  * ряд значков с самым частым (как панель инструментов у «Слоёв»);
  * строка поиска квартала и выдела (как строка «Найти слой»);
  * блок «Состояние» — как полоса сообщений QGIS: цветная полоска слева, галочка или крестик у каждой строки;
  * разделы в родных сворачиваемых группах QGIS (QgsCollapsibleGroupBox), свёрнутость запоминается;
  * строки-действия: значок и подпись, перенос длинных подписей, включённое действие подсвечено.

Цвета берутся из палитры QGIS (palette(...)), а не зашиты: панель выглядит родной и со светлой темой QGIS,
и с тёмной («Night Mapping»), и с любой темой окна из tema.py.

Строки панели — это те же действия (QAction), что и в меню «Лесовод-мост» и на панели инструментов,
поэтому состояние («нажата», «недоступна») везде одно и то же.
"""

import os

from qgis.PyQt.QtCore import QRect, QSize, Qt
from qgis.PyQt.QtGui import QColor, QIcon, QPalette
from qgis.PyQt.QtWidgets import (
    QDockWidget,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QStyle,
    QStyleOptionButton,
    QStylePainter,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

try:  # родные виджеты QGIS; без них — обычные Qt
    from qgis.gui import QgsCollapsibleGroupBox as _Gruppa
except ImportError:  # pragma: no cover
    from qgis.PyQt.QtWidgets import QGroupBox as _Gruppa

try:
    from qgis.gui import QgsFilterLineEdit as _Poisk
except ImportError:  # pragma: no cover
    _Poisk = QLineEdit

_SVERNUTO_PO_UMOLCHANIYU = ("Сервер и настройки", "Вид QGIS")
_ZELENYY = "#589632"   # зелёный QGIS
_KRASNYY = "#d9534f"
_ZHYOLTYY = "#e0a100"

_STIL = """
#LesovodPanelBody { background: transparent; }
#LesovodStatus { border: 1px solid palette(mid); border-left: 4px solid %(zelenyy)s; border-radius: 3px;
                 background: palette(base); }
#LesovodStatus[sostoyanie="vnimanie"] { border-left: 4px solid %(zhyoltyy)s; }
#LesovodStatus QLabel { background: transparent; }
#LesovodFooter { color: palette(dark); font-size: 8pt; }
QPushButton[stroka="true"] { border: 0; border-radius: 4px; background: transparent; padding: 0; text-align: left; }
QPushButton[stroka="true"]:hover { background: palette(midlight); }
QPushButton[stroka="true"]:pressed { background: palette(midlight); }
QPushButton[stroka="true"][aktiv="true"] { background: %(akcent)s; }
QPushButton[stroka="true"][glavnaya="true"] { background: %(akcent)s; }
QPushButton[stroka="true"][glavnaya="true"]:hover { background: %(akcent_temnee)s; }
QPushButton[stroka="true"]:focus { border: 1px solid %(akcent)s; }
"""


def _stil(akcent=None):
    """Стиль панели. akcent — цвет выделения из темы окна; без него — выделение из палитры QGIS."""
    if akcent:
        temnee = QColor(akcent).darker(118).name()
    else:
        akcent, temnee = "palette(highlight)", "palette(link)"
    return _STIL % {"zelenyy": _ZELENYY, "zhyoltyy": _ZHYOLTYY, "akcent": akcent, "akcent_temnee": temnee}


def _bez_amp(text):
    return text.replace("&&", "\0").replace("&", "").replace("\0", "&")


class _Stroka(QPushButton):
    """Строка-действие: значок, подпись (длинная обрезается «…», полная — во всплывающей подсказке),
    галочка у включённого. Связана с QAction. Рисуется сама, чтобы высота строк была ровной."""

    VYSOTA = 30
    _tekst_akcenta = None  # цвет подписи на акцентной подсветке; общий для всех строк панели (из темы окна)

    def __init__(self, action, glavnaya=False, parent=None):
        super().__init__(parent)
        self._action = action
        self._glavnaya = bool(glavnaya)
        self.setProperty("stroka", True)
        self.setProperty("glavnaya", self._glavnaya)
        self.setFocusPolicy(Qt.TabFocus)
        self.setCursor(Qt.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setFixedHeight(self.VYSOTA)
        self.clicked.connect(lambda _=False: action.trigger())
        action.changed.connect(self.obnovit)
        self.obnovit()

    def obnovit(self):
        action = self._action
        self.setToolTip(action.toolTip() or _bez_amp(action.text()))
        self.setStatusTip(action.statusTip())
        self.setEnabled(action.isEnabled())
        aktiv = action.isCheckable() and action.isChecked()
        if bool(self.property("aktiv")) != aktiv:
            self.setProperty("aktiv", aktiv)
            self.style().unpolish(self)
            self.style().polish(self)
        self.update()

    def sizeHint(self):  # noqa: N802 — имя задано Qt
        return QSize(120, self.VYSOTA)

    def minimumSizeHint(self):  # noqa: N802
        return QSize(60, self.VYSOTA)

    def paintEvent(self, event):  # noqa: N802
        action = self._action
        painter = QStylePainter(self)
        option = QStyleOptionButton()
        self.initStyleOption(option)
        option.text = ""
        option.icon = QIcon()
        painter.drawControl(QStyle.CE_PushButton, option)  # фон, рамка и подсветка — из стиля (QSS)

        aktiv = bool(self.property("aktiv")) or self._glavnaya
        palette = self.palette()
        group = QPalette.Active if self.isEnabled() else QPalette.Disabled
        if aktiv and self._tekst_akcenta is not None and self.isEnabled():
            color = self._tekst_akcenta
        else:
            color = palette.color(group, QPalette.HighlightedText if aktiv else QPalette.WindowText)

        rect = self.rect().adjusted(8, 0, -8, 0)
        icon_rect = QRect(rect.left(), (self.height() - 20) // 2, 20, 20)
        if not action.icon().isNull():
            action.icon().paint(painter, icon_rect, Qt.AlignCenter,
                                QIcon.Normal if self.isEnabled() else QIcon.Disabled)
        right = rect.right()
        if action.isCheckable():
            right -= 16
            if action.isChecked():
                painter.setPen(color)
                painter.drawText(QRect(rect.right() - 14, 0, 14, self.height()), Qt.AlignCenter, "✓")
        text_rect = QRect(rect.left() + 28, 0, max(10, right - rect.left() - 28), self.height())
        font = painter.font()
        font.setBold(self._glavnaya)
        painter.setFont(font)
        painter.setPen(color)
        text = painter.fontMetrics().elidedText(_bez_amp(action.text()), Qt.ElideRight, text_rect.width())
        painter.drawText(text_rect, Qt.AlignVCenter | Qt.AlignLeft, text)


class LesovodPanel(QDockWidget):
    """razdely: [(заголовок, [QAction | None, …]), …]; None — тонкий разделитель внутри раздела.

    status_rows — функция без аргументов -> [(состояние, текст), …], состояние: «ok» / «net» / «info».
    bystrye — [QAction | None, …] для ряда значков наверху. poisk — функция(текст) для строки поиска.
    glavnye — действия, выделенные цветом (главная кнопка раздела)."""

    def __init__(self, razdely, status_rows, bystrye=(), poisk=None, glavnye=(), versiya="", parent=None):
        super().__init__("Лесовод", parent)
        self.setObjectName("LesovodBridgePanel")
        self._status_rows = status_rows
        self._poisk = poisk

        content = QWidget()
        content.setObjectName("LesovodPanelBody")
        self._content = content
        content.setStyleSheet(_stil())
        root = QVBoxLayout(content)
        root.setContentsMargins(6, 6, 6, 6)
        root.setSpacing(6)

        if bystrye:
            root.addLayout(self._ryad_znachkov(bystrye))

        self.poisk = _Poisk()
        self.poisk.setPlaceholderText("Найти квартал / выдел: 35 12")
        self.poisk.setToolTip("Найти квартал / выдел в слоях Лесовода и ГИСлесхоза: «35 12» или «35» и Enter")
        if hasattr(self.poisk, "setClearButtonEnabled"):
            self.poisk.setClearButtonEnabled(True)
        self.poisk.returnPressed.connect(self._nayti)
        root.addWidget(self.poisk)

        self.status = QFrame()
        self.status.setObjectName("LesovodStatus")
        self.status_layout = QVBoxLayout(self.status)
        self.status_layout.setContentsMargins(8, 6, 8, 6)
        self.status_layout.setSpacing(3)
        root.addWidget(self.status)

        for nomer, (title, actions) in enumerate(razdely):
            group = _Gruppa(title)
            group.setObjectName(f"LesovodRazdel{nomer}")
            if hasattr(group, "setSettingGroup"):
                group.setSettingGroup("LesovodBridge/panel")
            if hasattr(group, "setSaveCollapsedState"):
                group.setSaveCollapsedState(True)
            if hasattr(group, "setCollapsed"):
                group.setCollapsed(title in _SVERNUTO_PO_UMOLCHANIYU)
            layout = QVBoxLayout(group)
            layout.setContentsMargins(2, 4, 2, 4)
            layout.setSpacing(1)
            for action in actions:
                if action is None:
                    line = QFrame()
                    line.setFrameShape(QFrame.HLine)
                    line.setFrameShadow(QFrame.Sunken)
                    layout.addWidget(line)
                    continue
                layout.addWidget(_Stroka(action, glavnaya=action in glavnye))
            root.addWidget(group)

        root.addStretch(1)
        if versiya:
            footer = QLabel(f"Лесовод-мост {versiya}")
            footer.setObjectName("LesovodFooter")
            footer.setAlignment(Qt.AlignRight)
            root.addWidget(footer)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setWidget(content)
        self.setWidget(scroll)
        self.setMinimumWidth(270)
        self.obnovit()

    def akcent(self, akcent=None, tekst=None):
        """Цвет выделения панели по теме окна (None — выделение палитры QGIS, как до темы)."""
        _Stroka._tekst_akcenta = QColor(tekst) if (akcent and tekst) else None
        self._content.setStyleSheet(_stil(akcent))
        for stroka in self.findChildren(_Stroka):
            stroka.update()

    @staticmethod
    def _ryad_znachkov(actions):
        row = QHBoxLayout()
        row.setSpacing(2)
        for action in actions:
            if action is None:
                line = QFrame()
                line.setFrameShape(QFrame.VLine)
                line.setFrameShadow(QFrame.Sunken)
                row.addWidget(line)
                continue
            button = QToolButton()
            button.setDefaultAction(action)
            button.setToolButtonStyle(Qt.ToolButtonIconOnly)
            button.setAutoRaise(True)
            button.setIconSize(QSize(22, 22))
            row.addWidget(button)
        row.addStretch(1)
        return row

    def _nayti(self):
        if self._poisk is not None:
            self._poisk(self.poisk.text())

    def obnovit(self):
        """Перерисовать блок «Состояние». Ошибка здесь не должна мешать панели."""
        try:
            rows = list(self._status_rows())
        except Exception as exc:  # noqa: BLE001
            rows = [("net", f"Состояние недоступно: {exc}")]
        while self.status_layout.count():
            item = self.status_layout.takeAt(0)
            if item.widget() is not None:
                item.widget().deleteLater()
        vnimanie = any(state == "net" for state, _text in rows)
        for state, text in rows:
            glyph, color = {"ok": ("✔", _ZELENYY), "net": ("✖", _KRASNYY)}.get(state, ("•", "palette(dark)"))
            line = QWidget()
            hbox = QHBoxLayout(line)
            hbox.setContentsMargins(0, 0, 0, 0)
            hbox.setSpacing(6)
            mark = QLabel(glyph)
            mark.setStyleSheet(f"color: {color}; font-weight: bold;")
            mark.setFixedWidth(14)
            mark.setAlignment(Qt.AlignTop | Qt.AlignHCenter)
            label = QLabel(text)
            label.setWordWrap(True)
            hbox.addWidget(mark)
            hbox.addWidget(label, 1)
            self.status_layout.addWidget(line)
        sostoyanie = "vnimanie" if vnimanie else "ok"
        if self.status.property("sostoyanie") != sostoyanie:
            self.status.setProperty("sostoyanie", sostoyanie)
            self.status.style().unpolish(self.status)
            self.status.style().polish(self.status)

    def showEvent(self, event):  # noqa: N802 — имя задано Qt
        self.obnovit()
        super().showEvent(event)


def versiya_plagina():
    """Версия из metadata.txt рядом с плагином (пусто, если не прочиталась)."""
    path = os.path.join(os.path.dirname(__file__), "metadata.txt")
    try:
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                if line.startswith("version="):
                    return line.split("=", 1)[1].strip()
    except OSError:
        pass
    return ""
