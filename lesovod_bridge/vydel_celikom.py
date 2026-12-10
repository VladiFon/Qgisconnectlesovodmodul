"""
«Отвести выдел целиком» и вырезание вложенных выделов.

1. Инструмент «Выдел целиком»: щёлкаете по выделу на карте — он выделяется на
   слое «Выдела» ГИСлесхоза, и открывается обычное окно «Привязать к делянке»
   (новая делянка или уже заведённая на этом выделе), только контур — весь выдел.
   Если под курсором несколько выделов (выдел в выделе), берётся самый маленький
   из тех, что содержат точку: чтобы взять внешний, щёлкните в его части,
   где вложенного нет.

2. Вложенные выдела. В ГИСлесхозе выдел внутри выдела — это отдельный полигон,
   лежащий поверх большого (у большого дырки нет). Целый выдел отводился бы
   вместе с ним. В окне привязки теперь есть список таких выделов с галочками:
   что отмечено — вырезается из контура (получается полигон с дыркой),
   площадь считается уже без них.

Ничего не меняет в базе ГИСлесхоза — только считает контур и отправляет его
в Лесовод тем же запросом, что и «Привязать выбранное к делянке».
"""

from qgis.core import QgsFeatureRequest, QgsGeometry, QgsPointXY, QgsRectangle, QgsWkbTypes
from qgis.gui import QgsMapToolEmitPoint
from qgis.PyQt.QtCore import Qt, pyqtSignal

from .otmetit_lk import KV_FIELDS, VD_FIELDS, OtmetkaError, _attr
from .ploshad_vydela import PloshadError, _ispravit, sloy_vydelov

MIN_DOLYA = 0.5   # доля вложенного полигона, лежащая внутри большого, чтобы считать его вложенным
MIN_GA = 0.0001   # обрезки меньше этого после вычитания — мусор от неточных границ


def _ploshad_ga(layer, geom):
    crs = layer.crs()
    if crs.isValid() and not crs.isGeographic():
        return geom.area() / 10000.0
    return None


def najti_vlozhennye(layer, feature):
    """Выдела слоя, лежащие (в основном) внутри feature: [{fid, kv, vd, ga, label, geom}]."""
    if not feature.hasGeometry():
        return []
    outer = _ispravit(QgsGeometry(feature.geometry()))
    request = QgsFeatureRequest().setFilterRect(outer.boundingBox())
    out = []
    for f in layer.getFeatures(request):
        if f.id() == feature.id() or not f.hasGeometry():
            continue
        g = _ispravit(QgsGeometry(f.geometry()))
        a = g.area()
        if a <= 0:
            continue
        inter = outer.intersection(g)
        if inter.isEmpty() or inter.area() / a < MIN_DOLYA:
            continue
        kv, vd = _attr(f, KV_FIELDS), _attr(f, VD_FIELDS)
        ga = _ploshad_ga(layer, g)
        label = f"кв. {kv or '?'} выд. {vd or '?'}" + (f" — {ga:.2f} га" if ga is not None else "")
        out.append({"fid": f.id(), "kv": kv, "vd": vd, "ga": ga, "label": label, "geom": g})
    out.sort(key=lambda x: (x["ga"] is None, x["ga"] or 0))
    return out


def _polygony(geom):
    """Оставить только полигональные части (разность иногда отдаёт коллекцию)."""
    if geom.type() == QgsWkbTypes.PolygonGeometry:
        return geom
    parts = [p for p in geom.asGeometryCollection() if p.type() == QgsWkbTypes.PolygonGeometry]
    return QgsGeometry.unaryUnion(parts) if parts else QgsGeometry()


def vychest(geom, vlozhennye_geoms):
    """geom минус все вложенные. OtmetkaError, если ничего не осталось."""
    result = _ispravit(QgsGeometry(geom))
    for g in vlozhennye_geoms:
        result = _ispravit(result.difference(g))
        if result.isEmpty():
            break
    result = _polygony(result)
    if result.isEmpty():
        raise OtmetkaError("После вырезания вложенных выделов от контура ничего не осталось — "
                           "снимите часть галочек.")
    return result


class VydelCelikomTool(QgsMapToolEmitPoint):
    """Щелчок по выделу -> signal(layer, feature)."""

    vydel_vybran = pyqtSignal(object, object)

    def __init__(self, canvas):
        super().__init__(canvas)
        self.canvas = canvas
        self.setCursor(Qt.CrossCursor)

    def canvasReleaseEvent(self, event):
        try:
            layer = sloy_vydelov()
        except PloshadError as exc:
            self.canvas.window().statusBar().showMessage(str(exc), 8000)
            return
        pt = self.toLayerCoordinates(layer, self.toMapCoordinates(event.pos()))
        tol = self.canvas.mapUnitsPerPixel() * 2
        rect = QgsRectangle(pt.x() - tol, pt.y() - tol, pt.x() + tol, pt.y() + tol)
        tochka = QgsGeometry.fromPointXY(QgsPointXY(pt))
        luchshiy, luchshaya_ploshad = None, None
        for f in layer.getFeatures(QgsFeatureRequest().setFilterRect(rect)):
            if not f.hasGeometry() or not f.geometry().intersects(tochka):
                continue
            a = f.geometry().area()
            if luchshiy is None or a < luchshaya_ploshad:
                luchshiy, luchshaya_ploshad = f, a
        if luchshiy is not None:
            self.vydel_vybran.emit(layer, luchshiy)
