"""
«Скрыть лесосеку кликом» (0.16.0).

Один клик по лесосеке — она сразу уходит с карт QGIS и телефона (пометка
на сервере «Лесовод»), без окон и подтверждений. Если под курсором лежит
несколько лесосек (они часто накладываются друг на друга), показывается
небольшой список — какие скрыть.

Клик по пустому месту ничего не делает. Правый клик выключает инструмент.
Ничего не удаляется: вернуть можно кнопкой «Вернуть» в сообщении, через
«Что не показывать на картах…» или пункт меню «Вернуть последнее скрытие».
"""

from qgis.core import (
    QgsCoordinateTransform,
    QgsDistanceArea,
    QgsFeatureRequest,
    QgsGeometry,
    QgsPointXY,
    QgsProject,
    QgsRectangle,
    QgsVectorLayer,
)
from qgis.gui import QgsMapToolEmitPoint
from qgis.PyQt.QtCore import Qt, pyqtSignal
from qgis.PyQt.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

from . import pometki

TOLERANCE_PX = 3
MAX_KANDIDATOV = 60


def _pole(layer, *names):
    have = {f.name().lower(): f.name() for f in layer.fields()}
    for name in names:
        if name in have:
            return have[name]
    return None


def _znach(feature, name):
    if not name:
        return None
    value = feature[name]
    return None if value is None or str(value) == "NULL" else value


def _vidim(layer):
    node = QgsProject.instance().layerTreeRoot().findLayer(layer.id())
    return node is None or node.isVisible()


def sloi_lesosek():
    """Слои проекта, в которых вообще бывают лесосеки, — сверху вниз по дереву слоёв."""
    out = []
    for layer in QgsProject.instance().mapLayers().values():
        if not isinstance(layer, QgsVectorLayer):
            continue
        kind = layer.customProperty("lesovod_bridge/kind") or ""
        if pometki.eto_gisleshoz(layer) or str(kind).startswith("delyanki") or kind == "lesokultury":
            out.append(layer)

    root = QgsProject.instance().layerTreeRoot()

    def poryadok(layer):
        node = root.findLayer(layer.id())
        if node is None:
            return (9999,)
        chain = []
        while node is not None and node.parent() is not None:
            parent = node.parent()
            chain.append(parent.children().index(node))
            node = parent
        return tuple(reversed(chain))

    out.sort(key=poryadok)
    return out


def ploshad_ga(layer, feature):
    """Площадь контура в гектарах (или None)."""
    if not feature.hasGeometry():
        return None
    geometriya = QgsGeometry(feature.geometry())
    crs = layer.crs()
    if crs.isValid() and not crs.isGeographic():
        return geometriya.area() / 10000.0
    try:
        area = QgsDistanceArea()
        area.setSourceCrs(crs, QgsProject.instance().transformContext())
        area.setEllipsoid("WGS84")
        return area.measureArea(geometriya) / 10000.0
    except Exception:  # noqa: BLE001 — площадь не главное, без неё список тоже работает
        return None


def _podpis(layer, feature, opisanie):
    chasti = [opisanie or ""]
    if not chasti[0]:
        nazvanie = _znach(feature, _pole(layer, "nazvanie", "name"))
        if nazvanie:
            chasti[0] = str(nazvanie)
    if not chasti[0]:
        chasti[0] = f"объект {feature.id()}"
    return chasti[0]


def kandidaty(canvas, map_point):
    """Все лесосеки под точкой клика: [{layer, feature, istochnik, klyuch, opisanie, podpis, ga}]."""
    crs_karty = canvas.mapSettings().destinationCrs()
    tol = max(canvas.mapUnitsPerPixel() * TOLERANCE_PX, 1e-9)
    najdeno, uzhe = [], set()
    for layer in sloi_lesosek():
        if not layer.isValid() or not _vidim(layer):
            continue
        try:
            perevod = QgsCoordinateTransform(crs_karty, layer.crs(), QgsProject.instance())
            tochka = perevod.transform(QgsPointXY(map_point))
            tochka_geom = QgsGeometry.fromPointXY(tochka)
            ramka = QgsRectangle(tochka.x() - tol, tochka.y() - tol, tochka.x() + tol, tochka.y() + tol)
            request = QgsFeatureRequest().setFilterRect(ramka)
            for f in layer.getFeatures(request):
                if not f.hasGeometry() or not f.geometry().intersects(tochka_geom):
                    continue
                try:
                    istochnik, klyuch, opisanie = pometki.odin(layer, f)
                except pometki.PometkiError:
                    continue
                kluch_polnyy = (istochnik, klyuch)
                if kluch_polnyy in uzhe:
                    continue
                uzhe.add(kluch_polnyy)
                najdeno.append({
                    "layer": layer, "feature": f, "istochnik": istochnik, "klyuch": klyuch,
                    "opisanie": opisanie, "podpis": _podpis(layer, f, opisanie),
                    "ga": ploshad_ga(layer, f),
                })
                if len(najdeno) >= MAX_KANDIDATOV:
                    return najdeno
        except Exception:  # noqa: BLE001 — один кривой слой не должен ломать клик
            continue
    najdeno.sort(key=lambda k: (k["ga"] is None, k["ga"] or 0))
    return najdeno


class VyborDialog(QDialog):
    """Если под кликом несколько лесосек — отметить галочками, какие скрыть."""

    def __init__(self, kandidaty, parent=None):
        super().__init__(parent)
        self.kandidaty = kandidaty
        self.setWindowTitle("Лесовод-мост: скрыть лесосеку")
        self.resize(760, 400)
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel(
            "Под курсором несколько лесосек (они накладываются). Отметьте, какие скрыть\n"
            "с карт QGIS и телефона. По умолчанию отмечена верхняя. Ничего не удаляется."))
        self.tablica = QTableWidget(0, 4)
        self.tablica.setHorizontalHeaderLabels(["", "Лесосека", "Слой", "Площадь, га"])
        self.tablica.verticalHeader().setVisible(False)
        self.tablica.setSelectionMode(QAbstractItemView.NoSelection)
        self.tablica.setEditTriggers(QAbstractItemView.NoEditTriggers)
        header = self.tablica.horizontalHeader()
        header.setSectionResizeMode(1, QHeaderView.Stretch)
        self.tablica.setColumnWidth(0, 30)
        self.tablica.setColumnWidth(2, 220)
        self.tablica.setRowCount(len(kandidaty))
        for row, k in enumerate(kandidaty):
            galochka = QTableWidgetItem("")
            galochka.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled)
            galochka.setCheckState(Qt.Checked if row == 0 else Qt.Unchecked)
            self.tablica.setItem(row, 0, galochka)
            for col, text in enumerate((k["podpis"], k["layer"].name(),
                                        f"{k['ga']:.2f}" if k["ga"] is not None else "—"), start=1):
                item = QTableWidgetItem(text)
                item.setFlags(Qt.ItemIsEnabled)
                self.tablica.setItem(row, col, item)
        self.tablica.itemClicked.connect(self._klik)
        lay.addWidget(self.tablica)
        knopki = QHBoxLayout()
        self.vse = QCheckBox("Отметить все")
        self.vse.toggled.connect(self._vse)
        knopki.addWidget(self.vse)
        knopki.addStretch(1)
        lay.addLayout(knopki)
        buttons = QDialogButtonBox()
        self.b_skryt = buttons.addButton("Скрыть отмеченные", QDialogButtonBox.AcceptRole)
        buttons.addButton("Отмена", QDialogButtonBox.RejectRole)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        lay.addWidget(buttons)

    def _klik(self, item):
        if item.column() == 0:
            return
        galochka = self.tablica.item(item.row(), 0)
        galochka.setCheckState(Qt.Unchecked if galochka.checkState() == Qt.Checked else Qt.Checked)

    def _vse(self, checked):
        for row in range(self.tablica.rowCount()):
            self.tablica.item(row, 0).setCheckState(Qt.Checked if checked else Qt.Unchecked)

    def vybrannye(self):
        out = []
        for row in range(self.tablica.rowCount()):
            if self.tablica.item(row, 0).checkState() == Qt.Checked:
                out.append(self.kandidaty[row])
        return out


class SkrytKlikTool(QgsMapToolEmitPoint):
    """Щелчок по лесосеке -> signal(najdeno) со списком кандидатов."""

    najdeno = pyqtSignal(list)

    def __init__(self, canvas):
        super().__init__(canvas)
        self.canvas = canvas
        self.setCursor(Qt.CrossCursor)

    def canvasReleaseEvent(self, event):
        if event.button() == Qt.RightButton:
            if self.action() is not None:
                self.action().setChecked(False)
            self.canvas.unsetMapTool(self)
            return
        self.najdeno.emit(kandidaty(self.canvas, self.toMapCoordinates(event.pos())))
