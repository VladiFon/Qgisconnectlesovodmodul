"""
«Рабочий вид QGIS» (0.17.0).

Убирает из окна QGIS то, чем лесничий не пользуется (панели растра, баз данных, веба,
браузер, стили слоя, процессинг…), и в любой момент возвращает всё обратно.

Принцип безопасности: плагин запоминает ровно то, что он сам спрятал (в настройках профиля),
и «Обычный вид» включает только это. Чужое (панели ГИСлесхоза, ваши собственные панели)
не трогается ни при включении, ни при возврате. Проекты, слои и данные не меняются.

Имена панелей в разных версиях QGIS немного отличаются, поэтому поиск идёт по имени
объекта без учёта регистра; что не нашлось — просто остаётся на месте.
"""

from qgis.core import QgsProject, QgsSettings
from qgis.PyQt.QtWidgets import QDockWidget, QToolBar

_GROUP = "LesovodBridge/vid"
_KEY_SKRYTO = f"{_GROUP}/skryto"
_KEY_VKLYUCHEN = f"{_GROUP}/vkluchen"
_KEY_PRI_ZAPUSKE = f"{_GROUP}/pri_zapuske"

# Панели инструментов, которые прячем (objectName в нижнем регистре).
# Остаются: файл/проект, навигация по карте, атрибуты (определить, выделить, измерить),
# выделение, базовое редактирование, панели ГИСлесхоза и «Лесовод-мост».
TOOLBARS = {
    "madvanceddigitizetoolbar",
    "mshapedigitizetoolbar",
    "mrastertoolbar",
    "mvectortoolbar",
    "mdatabasetoolbar",
    "mwebtoolbar",
    "mmeshtoolbar",
    "mhelptoolbar",
    "mlabeltoolbar",
    "mannotationstoolbar",
    "msnappingtoolbar",
    "mlayertoolbar",
}

# Меню, которые прячем: по objectName меню или по подписи (на случай другого перевода).
MENUS = {"mrastermenu", "mdatabasemenu", "mwebmenu", "mmeshmenu"}
MENUS_PODPISI = {"растр", "база данных", "интернет", "mesh", "сетка", "raster", "database", "web"}

# Панели-«доки»: прячем те, чьё имя содержит одну из этих частей.
DOCKS = (
    "browser",
    "overview",
    "order",
    "styling",
    "toolbox",
    "undo",
    "gps",
    "statistic",
    "bookmark",
    "elevation",
    "temporal",
    "tilescale",
    "advanceddigitizing",
)
# Эти не трогаем никогда: панель слоёв (точное имя) и всё, что относится к Лесоводу / ГИСлесхозу (по части имени).
DOCKS_OSTAVIT_TOCHNO = ("layers", "layer panel")
DOCKS_OSTAVIT = ("lesovod", "gisles", "chtozdes")


# ---------------------------------------------------------------- память ---

def _spisok(key):
    value = QgsSettings().value(key, [])
    if value is None or value == "":
        return []
    if isinstance(value, str):
        return [value]
    return [str(v) for v in value]


def _zapisat(key, items):
    QgsSettings().setValue(key, list(items))


def vklyuchen():
    """Рабочий вид сейчас включён (мы что-то спрятали и ещё не вернули)."""
    return bool(QgsSettings().value(_KEY_VKLYUCHEN, False, type=bool))


def pri_zapuske():
    return bool(QgsSettings().value(_KEY_PRI_ZAPUSKE, False, type=bool))


def zapomnit_pri_zapuske(value):
    QgsSettings().setValue(_KEY_PRI_ZAPUSKE, bool(value))


# ---------------------------------------------------------------- поиск ---

def _klyuch_menyu(action):
    menu = action.menu()
    name = (menu.objectName() if menu is not None else "") or ""
    return name or action.text().replace("&", "").strip()


def _menyu_nuzhno_skryt(action):
    menu = action.menu()
    if menu is None:
        return False
    name = (menu.objectName() or "").lower()
    text = action.text().replace("&", "").strip().lower()
    return name in MENUS or text in MENUS_PODPISI


def _dok_nuzhno_skryt(dock):
    name = (dock.objectName() or "").lower()
    title = (dock.windowTitle() or "").lower()
    if name in DOCKS_OSTAVIT_TOCHNO or any(p in name for p in DOCKS_OSTAVIT):
        return False
    if "лесовод" in title or "гислесхоз" in title or title in ("слои", "layers"):
        return False
    return any(p in name for p in DOCKS)


# ------------------------------------------------------------ действия ---

def primenit(iface):
    """Спрятать лишнее. Возвращает число спрятанного (панелей, меню)."""
    win = iface.mainWindow()
    skryto = _spisok(_KEY_SKRYTO)
    chislo = 0

    for toolbar in win.findChildren(QToolBar):
        name = toolbar.objectName()
        if name.lower() in TOOLBARS and toolbar.isVisible():
            toolbar.setVisible(False)
            if f"tb:{name}" not in skryto:
                skryto.append(f"tb:{name}")
            chislo += 1

    for dock in win.findChildren(QDockWidget):
        if dock.isVisible() and _dok_nuzhno_skryt(dock):
            dock.setVisible(False)
            if f"dock:{dock.objectName()}" not in skryto:
                skryto.append(f"dock:{dock.objectName()}")
            chislo += 1

    menubar = win.menuBar()
    for action in menubar.actions():
        if action.isVisible() and _menyu_nuzhno_skryt(action):
            action.setVisible(False)
            key = f"menu:{_klyuch_menyu(action)}"
            if key not in skryto:
                skryto.append(key)
            chislo += 1

    _zapisat(_KEY_SKRYTO, skryto)
    QgsSettings().setValue(_KEY_VKLYUCHEN, True)
    return chislo


def vernut(iface):
    """Вернуть всё, что спрятали мы. Возвращает число возвращённого."""
    win = iface.mainWindow()
    skryto = _spisok(_KEY_SKRYTO)
    chislo = 0
    toolbars = {t.objectName(): t for t in win.findChildren(QToolBar)}
    docks = {d.objectName(): d for d in win.findChildren(QDockWidget)}
    menus = {_klyuch_menyu(a): a for a in win.menuBar().actions()}
    for item in skryto:
        kind, _sep, name = item.partition(":")
        target = {"tb": toolbars, "dock": docks, "menu": menus}.get(kind, {}).get(name)
        if target is not None:
            target.setVisible(True)
            chislo += 1
    _zapisat(_KEY_SKRYTO, [])
    QgsSettings().setValue(_KEY_VKLYUCHEN, False)
    return chislo


# ------------------------------------------------------ порядок в слоях ---

GRUPPA_LESOVOD = "Лесовод (сервер)"
GRUPPA_GISLESHOZ = "ГИСлесхоз"
_IMENA_GISLESHOZ = {"кварталы", "выдела", "лесосеки", "лесничества", "лесхозы", "лесхоз", "квартальная сеть"}


def _gruppa_sloya(layer):
    from . import okraska, server_layers

    if layer.customProperty("lesovod_bridge/kind") in server_layers.VIDY:
        return GRUPPA_LESOVOD
    try:
        gisleshoz_ids = {lr.id() for lr in okraska.gisleshoz_lesoseki_layers()}
    except Exception:  # noqa: BLE001 — упорядочивание не должно ронять QGIS
        gisleshoz_ids = set()
    if layer.id() in gisleshoz_ids or layer.name().strip().lower() in _IMENA_GISLESHOZ:
        return GRUPPA_GISLESHOZ
    return None


def uporyadochit_sloi():
    """Разложить слои проекта по группам «Лесовод (сервер)» / «ГИСлесхоз».
    Слои не удаляются и не переименовываются, меняется только положение в панели слоёв.
    Возвращает {группа: сколько слоёв перенесено}."""
    project = QgsProject.instance()
    root = project.layerTreeRoot()
    po_gruppam = {}
    for layer in project.mapLayers().values():
        if layer.customProperty("lesovod_bridge/lk_nakladka"):
            continue  # служебная накладка «лесосеки на культурах» живёт при своём слое
        gruppa = _gruppa_sloya(layer)
        if gruppa:
            po_gruppam.setdefault(gruppa, []).append(layer)

    itog = {}
    # вставляем снизу вверх: сверху в итоге «Лесовод», потом «ГИСлесхоз»
    for gruppa in (GRUPPA_GISLESHOZ, GRUPPA_LESOVOD):
        sloi = po_gruppam.get(gruppa)
        if not sloi:
            continue
        group = root.findGroup(gruppa) or root.insertGroup(0, gruppa)
        peremescheno = 0
        for layer in sloi:
            node = root.findLayer(layer.id())
            if node is None or node.parent() is group:
                continue
            group.addChildNode(node.clone())
            node.parent().removeChildNode(node)
            peremescheno += 1
        itog[gruppa] = peremescheno
    return itog
