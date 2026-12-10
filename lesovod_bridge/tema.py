"""
Оформление окна QGIS (0.19.0).

Не только цвет: тема накладывается стилем (QSS) на главное окно QGIS и меняет внешний вид самих
элементов — поля ввода, списки, кнопки, флажки и переключатели, вкладки, заголовки панелей (со своими
значками «закрыть» и «открепить»), панели инструментов с разделителями, меню, полосы прокрутки.
Тёмная «шапка» (меню, заголовки панелей, строка состояния), светлые рабочие поля.

Проекты, слои, их стили и данные не меняются. «Как в QGIS» снимает тему и возвращает тот стиль окна,
который был до неё. Если какое-то окно с углублённым оформлением выглядит не так, как нужно, его можно
выключить отдельно («Оформление: поля, кнопки, флажки») — останутся только цвета.

Значки панелей инструментов в QGIS тёмные, поэтому панели инструментов оставлены светлыми.

Картинки для стрелок списков, флажков и кнопок панелей рисуются при включении темы (SVG, в цвет темы)
во временную папку; QSS ссылается на них по пути.

Фон карты (холст) красится отдельно и необязательно: очень светлым тоном темы.
В проекте цвет фона не записывается — меняется только вид на экране.
"""

import os
import tempfile

from qgis.core import QgsProject, QgsSettings
from qgis.PyQt.QtGui import QColor

_GROUP = "LesovodBridge/tema"
_KEY_TEMA = f"{_GROUP}/nazvanie"
_KEY_FON = f"{_GROUP}/fon_karty"
_KEY_POLNOE = f"{_GROUP}/polnoe"

NET = "net"
PO_UMOLCHANIYU = "hvoya"

# Цвета. shapka — тёмная «шапка»; toolbar — панели инструментов (светлые: значки QGIS тёмные);
# panel / panel_alt / lista — фоны панелей, кнопок и заголовков таблиц, списков и полей; akcent — выделение,
# фокус, главная кнопка.
TEMY = {
    "hvoya": {
        "nazvanie": "Хвоя — тёмно-зелёная",
        "shapka": "#1f4d36", "shapka_text": "#f2f7f1", "shapka_hover": "#2e6a4a",
        "toolbar": "#dde9d9", "hover": "#c9dcc4",
        "panel": "#f3f7f1", "panel_alt": "#e2ecdd", "lista": "#fbfdfa",
        "text": "#1d2b22", "border": "#9db8a2",
        "akcent": "#2e7d4f", "akcent_text": "#ffffff", "scroll": "#8fb39a",
        "karta": "#f4f8f1",
    },
    "moh": {
        "nazvanie": "Мох — оливково-зелёная",
        "shapka": "#4b5a2a", "shapka_text": "#f6f7ec", "shapka_hover": "#62753a",
        "toolbar": "#e6e9d3", "hover": "#d6dbbb",
        "panel": "#f6f6ea", "panel_alt": "#e8ead3", "lista": "#fcfcf6",
        "text": "#28301a", "border": "#b4b88f",
        "akcent": "#6b8a2f", "akcent_text": "#ffffff", "scroll": "#a9b87a",
        "karta": "#f7f6ea",
    },
    "myata": {
        "nazvanie": "Мята — светло-зелёная",
        "shapka": "#cfe5d3", "shapka_text": "#1d3a2a", "shapka_hover": "#b9d9c0",
        "toolbar": "#e6f1e8", "hover": "#d3e8d8",
        "panel": "#f4faf5", "panel_alt": "#e3efe6", "lista": "#ffffff",
        "text": "#1d2b22", "border": "#a8c9b0",
        "akcent": "#43a066", "akcent_text": "#ffffff", "scroll": "#a6cdb1",
        "karta": "#f6fbf7",
    },
    "grafit": {
        "nazvanie": "Графит — серая, акцент QGIS",
        "shapka": "#3a4249", "shapka_text": "#f1f4f6", "shapka_hover": "#4c565e",
        "toolbar": "#e9ecee", "hover": "#d9dee2",
        "panel": "#f4f5f6", "panel_alt": "#e4e7ea", "lista": "#ffffff",
        "text": "#222a30", "border": "#b3bcc3",
        "akcent": "#589632", "akcent_text": "#ffffff", "scroll": "#aeb8bf",
        "karta": "#ffffff",
    },
}
PORYADOK = ("hvoya", "moh", "myata", "grafit")

# --- стиль (QSS). Токены @имя@ заменяются цветами темы, @img@ — папкой с картинками темы. -----------------

# Цвет и «шапка»: безопасная часть, действует всегда.
_QSS_TSVET = """
QMenuBar { background: @shapka@; color: @shapka_text@; }
QMenuBar::item { background: transparent; padding: 4px 9px; }
QMenuBar::item:selected, QMenuBar::item:pressed { background: @shapka_hover@; }
QMenu { background: @panel@; color: @text@; border: 1px solid @border@; }
QMenu::item:selected { background: @akcent@; color: @akcent_text@; }
QMenu::item:disabled { color: #8a948d; }
QMenu::separator { height: 1px; background: @border@; margin: 3px 6px; }
QToolBar { background: @toolbar@; border: 0; spacing: 2px; padding: 1px; }
QToolBar QToolButton:hover { background: @hover@; border: 1px solid @border@; border-radius: 3px; }
QToolBar QToolButton:checked, QToolBar QToolButton:pressed { background: @hover@; border: 1px solid @akcent@; border-radius: 3px; }
QDockWidget::title { background: @shapka@; color: @shapka_text@; padding: 4px 6px; }
QStatusBar { background: @shapka@; color: @shapka_text@; }
QStatusBar QLabel { color: @shapka_text@; }
QTabBar::tab { background: @panel_alt@; color: @text@; padding: 4px 10px; border: 1px solid @border@; border-bottom: 0; }
QTabBar::tab:selected { background: @shapka@; color: @shapka_text@; }
QTabBar::tab:hover:!selected { background: @hover@; }
QTreeView, QTreeWidget, QListView, QListWidget, QTableView, QTableWidget {
    background: @lista@; alternate-background-color: @panel_alt@; color: @text@;
    selection-background-color: @akcent@; selection-color: @akcent_text@;
}
QHeaderView::section { background: @panel_alt@; color: @text@; border: 1px solid @border@; padding: 2px 4px; }
QLineEdit, QTextEdit, QPlainTextEdit { selection-background-color: @akcent@; selection-color: @akcent_text@; }
QDialogButtonBox QPushButton { background: @panel_alt@; color: @text@; border: 1px solid @border@; border-radius: 3px; padding: 3px 12px; min-height: 18px; }
QDialogButtonBox QPushButton:hover { background: @hover@; }
QDialogButtonBox QPushButton:default { border: 1px solid @akcent@; }
QProgressBar { border: 1px solid @border@; border-radius: 3px; text-align: center; }
QProgressBar::chunk { background: @akcent@; }
QScrollBar:vertical { background: @panel_alt@; width: 12px; margin: 0; }
QScrollBar::handle:vertical { background: @scroll@; min-height: 24px; border-radius: 5px; margin: 1px; }
QScrollBar:horizontal { background: @panel_alt@; height: 12px; margin: 0; }
QScrollBar::handle:horizontal { background: @scroll@; min-width: 24px; border-radius: 5px; margin: 1px; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; }
QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }
QToolTip { background: @shapka@; color: @shapka_text@; border: 1px solid @border@; padding: 2px 4px; }
"""

# Углублённое оформление (0.19.0): переопределяет правила выше и добавляет вид самих элементов.
# Группы (QGroupBox) не трогаем: сворачиваемые группы QGIS рисуют себя сами.
_QSS_POLNOE = """
/* ---- окно и разделители панелей ---- */
QDialog { background: @panel@; }
QMainWindow::separator { background: @panel_alt@; width: 3px; height: 3px; }
QMainWindow::separator:hover { background: @akcent@; }

/* ---- меню ---- */
QMenuBar::item { border-radius: 3px; margin: 2px 1px; }
QMenu { padding: 4px 0; }
QMenu::item { padding: 5px 26px 5px 28px; margin: 0 4px; border-radius: 3px; }
QMenu::icon { padding-left: 6px; }
QMenu::indicator { width: 14px; height: 14px; left: 6px; }
QMenu::indicator:non-exclusive:checked { image: url(@img@/tick.svg); }
QMenu::indicator:exclusive:checked { image: url(@img@/dot.svg); }

/* ---- панели инструментов ---- */
QToolBar { border-bottom: 1px solid @border@; spacing: 3px; padding: 2px 4px; }
QToolBar::separator:horizontal { background: @border@; width: 1px; margin: 4px 3px; }
QToolBar::separator:vertical { background: @border@; height: 1px; margin: 3px 4px; }
QToolBar QToolButton { border: 1px solid transparent; border-radius: 3px; padding: 2px; }
QToolBar QToolButton[popupMode="1"] { padding-right: 14px; }
QToolBar QToolButton::menu-button { border: 0; width: 13px; }
QToolBar QToolButton::menu-arrow, QToolBar QToolButton::menu-indicator {
    image: url(@img@/arrow_down.svg); width: 7px; height: 7px; }
QToolBar QToolButton::menu-indicator { subcontrol-origin: padding; subcontrol-position: bottom right; right: 3px; bottom: 4px; }
QToolBar QToolButton:disabled { background: transparent; border: 1px solid transparent; }

/* ---- заголовки панелей: свои значки «закрыть» и «открепить» ---- */
QDockWidget { titlebar-close-icon: url(@img@/dock_close.svg); titlebar-normal-icon: url(@img@/dock_float.svg); }
QDockWidget::title { padding: 5px 8px; text-align: left; }
QDockWidget::close-button, QDockWidget::float-button { background: transparent; border: 0; border-radius: 3px; padding: 1px; }
QDockWidget::close-button:hover, QDockWidget::float-button:hover { background: @shapka_hover@; }

/* ---- вкладки: тонкая линия цвета акцента под выбранной ---- */
QTabWidget::pane { border: 1px solid @border@; top: -1px; background: @panel@; }
QTabBar::tab { background: transparent; color: @text@; padding: 5px 12px; border: 0 solid transparent; margin-right: 1px; }
QTabBar::tab:top { border-bottom: 2px solid transparent; }
QTabBar::tab:bottom { border-top: 2px solid transparent; }
QTabBar::tab:selected { background: @panel@; color: @text@; }
QTabBar::tab:top:selected { border-bottom: 2px solid @akcent@; }
QTabBar::tab:bottom:selected { border-top: 2px solid @akcent@; }
QTabBar::tab:hover:!selected { background: @hover@; }

/* ---- строка состояния: поля на тёмном фоне ---- */
QStatusBar::item { border: 0; }
QStatusBar QCheckBox { color: @shapka_text@; }
QStatusBar QToolButton { color: @shapka_text@; }

/* ---- поля ввода ---- */
QLineEdit, QAbstractSpinBox, QComboBox, QTextEdit, QPlainTextEdit {
    background: @lista@; color: @text@; border: 1px solid @border@; border-radius: 3px; padding: 2px 6px; min-height: 18px; }
QLineEdit:focus, QAbstractSpinBox:focus, QComboBox:focus, QTextEdit:focus, QPlainTextEdit:focus { border: 1px solid @akcent@; }
QLineEdit:read-only { background: @panel_alt@; }
QLineEdit:disabled, QAbstractSpinBox:disabled, QComboBox:disabled, QTextEdit:disabled, QPlainTextEdit:disabled {
    background: @panel_alt@; color: #8a948d; }
QComboBox { padding-right: 22px; }
QComboBox::drop-down { subcontrol-origin: padding; subcontrol-position: center right; width: 20px; border: 0; }
QComboBox::down-arrow { image: url(@img@/arrow_down.svg); width: 8px; height: 8px; }
QComboBox QAbstractItemView { background: @lista@; color: @text@; border: 1px solid @border@; outline: 0;
    selection-background-color: @akcent@; selection-color: @akcent_text@; }
QAbstractSpinBox { padding-right: 18px; }
QAbstractSpinBox::up-button { subcontrol-origin: border; subcontrol-position: top right; width: 16px; border: 0; }
QAbstractSpinBox::down-button { subcontrol-origin: border; subcontrol-position: bottom right; width: 16px; border: 0; }
QAbstractSpinBox::up-arrow { image: url(@img@/arrow_up.svg); width: 7px; height: 7px; }
QAbstractSpinBox::down-arrow { image: url(@img@/arrow_down.svg); width: 7px; height: 7px; }
QStatusBar QLineEdit, QStatusBar QAbstractSpinBox, QStatusBar QComboBox { min-height: 16px; padding-top: 0; padding-bottom: 0; }

/* ---- кнопки ---- */
QPushButton { background: @panel_alt@; color: @text@; border: 1px solid @border@; border-radius: 3px; padding: 3px 12px; min-height: 20px; }
QPushButton:hover { background: @hover@; }
QPushButton:pressed { background: @border@; }
QPushButton:checked { background: @hover@; border: 1px solid @akcent@; }
QPushButton:focus { border: 1px solid @akcent@; }
QPushButton:disabled { background: @panel@; color: #8a948d; border: 1px solid @panel_alt@; }
QPushButton:flat { background: transparent; border: 1px solid transparent; }
QPushButton:flat:hover { background: @hover@; }
QDialogButtonBox QPushButton:default { background: @akcent@; color: @akcent_text@; border: 1px solid @akcent@; }
QDialogButtonBox QPushButton:default:hover { background: @akcent_dark@; border: 1px solid @akcent_dark@; }
QDialogButtonBox QPushButton:default:disabled { background: @panel_alt@; color: #8a948d; border: 1px solid @panel_alt@; }

/* ---- флажки и переключатели ---- */
QCheckBox, QRadioButton { spacing: 6px; }
QCheckBox::indicator, QTreeView::indicator, QListView::indicator, QTableView::indicator { width: 14px; height: 14px; }
QCheckBox::indicator:unchecked, QTreeView::indicator:unchecked, QListView::indicator:unchecked,
QTableView::indicator:unchecked { image: url(@img@/check_off.svg); }
QCheckBox::indicator:checked, QTreeView::indicator:checked, QListView::indicator:checked,
QTableView::indicator:checked { image: url(@img@/check_on.svg); }
QCheckBox::indicator:indeterminate, QTreeView::indicator:indeterminate, QListView::indicator:indeterminate,
QTableView::indicator:indeterminate { image: url(@img@/check_part.svg); }
QCheckBox::indicator:unchecked:disabled { image: url(@img@/check_off_dis.svg); }
QCheckBox::indicator:checked:disabled { image: url(@img@/check_on_dis.svg); }
QRadioButton::indicator { width: 14px; height: 14px; }
QRadioButton::indicator:unchecked { image: url(@img@/radio_off.svg); }
QRadioButton::indicator:checked { image: url(@img@/radio_on.svg); }

/* ---- списки и таблицы ---- */
QTableView { gridline-color: @panel_alt@; }
QHeaderView::section { border: 0; border-right: 1px solid @border@; border-bottom: 1px solid @border@; padding: 3px 6px; }
QListView::item:hover, QTreeView::item:hover { background: @hover@; }
QListView::item:selected, QTreeView::item:selected, QTableView::item:selected { background: @akcent@; color: @akcent_text@; }

/* ---- полосы прокрутки ---- */
QScrollBar::handle:vertical:hover, QScrollBar::handle:horizontal:hover { background: @akcent@; }
"""

# Свойство главного окна, где лежит стиль, который был до нас (чтобы вернуть его точно таким же).
_SVOYSTVO_ISHODNYY = "lesovod_bridge_ishodnyy_stil"


# ----------------------------------------------------------- картинки темы ---

def _svg(width, height, body):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
            f'viewBox="0 0 {width} {height}">{body}</svg>')


def _kartinki(colors):
    """{имя файла: текст SVG} для темы: стрелки, флажки, переключатели, значки панелей."""
    text, akcent, border = colors["text"], colors["akcent"], colors["border"]
    lista, panel_alt, shapka_text = colors["lista"], colors["panel_alt"], colors["shapka_text"]
    off_dis, on_dis = "#c9cfcb", "#b3bcb6"

    def arrow(points, color):
        return _svg(8, 8, f'<path d="{points}" fill="{color}"/>')

    def box(fill, stroke, inner=""):
        return _svg(14, 14, f'<rect x="0.5" y="0.5" width="13" height="13" rx="2.5" fill="{fill}" stroke="{stroke}"/>{inner}')

    tick = '<path d="M3.6 7.2 L6 9.6 L10.6 4.4" fill="none" stroke="#fff" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/>'
    dash = '<path d="M3.6 7 H10.4" stroke="#fff" stroke-width="2" stroke-linecap="round"/>'

    def radio(fill, stroke, inner=""):
        return _svg(14, 14, f'<circle cx="7" cy="7" r="6.5" fill="{fill}" stroke="{stroke}"/>{inner}')

    return {
        "arrow_down.svg": arrow("M1 2.5 L4 5.8 L7 2.5", "none").replace(
            'fill="none"', f'fill="none" stroke="{text}" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"'),
        "arrow_up.svg": arrow("M1 5.5 L4 2.2 L7 5.5", "none").replace(
            'fill="none"', f'fill="none" stroke="{text}" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"'),
        "check_off.svg": box(lista, border),
        "check_on.svg": box(akcent, akcent, tick),
        "check_part.svg": box(akcent, akcent, dash),
        "check_off_dis.svg": box(panel_alt, off_dis),
        "check_on_dis.svg": box(on_dis, on_dis, tick),
        "radio_off.svg": radio(lista, border),
        "radio_on.svg": radio(lista, akcent, f'<circle cx="7" cy="7" r="3.2" fill="{akcent}"/>'),
        "tick.svg": _svg(14, 14, f'<path d="M3 7.4 L6 10.2 L11 4" fill="none" stroke="{akcent}" '
                                 f'stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/>'),
        "dot.svg": _svg(14, 14, f'<circle cx="7" cy="7" r="2.6" fill="{akcent}"/>'),
        "dock_close.svg": _svg(12, 12, f'<path d="M2.5 2.5 L9.5 9.5 M9.5 2.5 L2.5 9.5" stroke="{shapka_text}" '
                                       f'stroke-width="1.4" stroke-linecap="round"/>'),
        "dock_float.svg": _svg(12, 12, f'<rect x="2" y="3.6" width="6.4" height="6.4" rx="1" fill="none" '
                                       f'stroke="{shapka_text}" stroke-width="1.2"/>'
                                       f'<path d="M4.2 3.6 V2 H10 V7.8 H8.4" fill="none" stroke="{shapka_text}" stroke-width="1.2"/>'),
    }


def papka_kartinok(key):
    """Папка с картинками темы; рисует их, если ещё нет или цвета темы поменялись. Пусто — не удалось."""
    colors = TEMY.get(key)
    if not colors:
        return ""
    papka = os.path.join(tempfile.gettempdir(), "lesovod_bridge_tema", key)
    try:
        os.makedirs(papka, exist_ok=True)
        for name, content in _kartinki(colors).items():
            path = os.path.join(papka, name)
            try:
                with open(path, encoding="utf-8") as fh:
                    if fh.read() == content:
                        continue
            except OSError:
                pass
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(content)
    except OSError:
        return ""  # без картинок — только цвета, окно остаётся рабочим
    return papka.replace("\\", "/")


# ---------------------------------------------------------------- память ---

def tema():
    """Ключ выбранной темы: «hvoya» / «moh» / «myata» / «grafit» / «net» («Как в QGIS»)."""
    value = str(QgsSettings().value(_KEY_TEMA, PO_UMOLCHANIYU) or PO_UMOLCHANIYU)
    return value if value == NET or value in TEMY else PO_UMOLCHANIYU


def zapomnit_temu(key):
    QgsSettings().setValue(_KEY_TEMA, key)


def fon_karty():
    """Красить ли фон карты в цвет темы."""
    return bool(QgsSettings().value(_KEY_FON, True, type=bool))


def zapomnit_fon_karty(value):
    QgsSettings().setValue(_KEY_FON, bool(value))


def polnoe():
    """Углублённое оформление (поля, кнопки, флажки, вкладки) или только цвета."""
    return bool(QgsSettings().value(_KEY_POLNOE, True, type=bool))


def zapomnit_polnoe(value):
    QgsSettings().setValue(_KEY_POLNOE, bool(value))


# -------------------------------------------------------------- применение ---

def qss(key, polnoe_=True):
    """Текст стиля для темы (пусто для «Как в QGIS» и неизвестного ключа)."""
    colors = TEMY.get(key)
    if not colors:
        return ""
    text = _QSS_TSVET
    papka = papka_kartinok(key) if polnoe_ else ""
    if polnoe_ and papka:
        text += _QSS_POLNOE
    elif polnoe_:  # картинки не нарисовались: берём всё, кроме правил, которые на них ссылаются
        text += "\n".join(
            block for block in _QSS_POLNOE.split("\n\n")
            if "@img@" not in block)
    values = dict(colors)
    values["akcent_dark"] = QColor(colors["akcent"]).darker(118).name()
    values["img"] = papka
    for name, value in values.items():
        text = text.replace(f"@{name}@", value)
    return text


def _snyat_stil(win):
    ishodnyy = win.property(_SVOYSTVO_ISHODNYY)
    if ishodnyy is not None:
        win.setStyleSheet(ishodnyy)
        win.setProperty(_SVOYSTVO_ISHODNYY, None)


def _nalozhit_stil(win, key):
    _snyat_stil(win)  # снять свою предыдущую тему, запомнив стиль до нас
    text = qss(key, polnoe())
    if not text:
        return
    win.setProperty(_SVOYSTVO_ISHODNYY, win.styleSheet())
    win.setStyleSheet(win.styleSheet() + "\n" + text)


def _fon(iface, key):
    canvas = iface.mapCanvas()
    colors = TEMY.get(key)
    if colors and fon_karty():
        canvas.setCanvasColor(QColor(colors["karta"]))
    else:
        canvas.setCanvasColor(QgsProject.instance().backgroundColor())
    canvas.refresh()


def primenit(iface, key=None):
    """Включить тему key (по умолчанию — сохранённую). Возвращает применённый ключ."""
    key = key or tema()
    _nalozhit_stil(iface.mainWindow(), key)
    _fon(iface, key)
    return key


def snyat(iface):
    """Вернуть окно и фон карты, как было до темы. Сохранённый выбор не меняется."""
    _snyat_stil(iface.mainWindow())
    _fon(iface, NET)


def obnovit_fon(iface):
    """Заново поставить фон карты по выбранной теме (после открытия проекта QGIS сбрасывает фон)."""
    _fon(iface, tema())
