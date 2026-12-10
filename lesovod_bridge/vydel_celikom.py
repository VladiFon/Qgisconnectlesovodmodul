"""
Вложенные выдела при привязке контура к делянке.

В ГИСлесхозе выдел внутри выдела — это отдельный полигон, лежащий поверх большого (у большого
дырки нет). В окне «Привязать к делянке» для таких выделов показывается список с галочками:
что отмечено — вырезается из контура (получается полигон с дыркой), площадь считается уже без них.

Сам отвод делянок (в том числе «выдел целиком») делает модуль ГИСлесхоз, не этот плагин.
Ничего не меняет в базе ГИСлесхоза.
"""

from qgis.core import QgsFeatureRequest, QgsGeometry, QgsWkbTypes

from .otmetit_lk import KV_FIELDS, VD_FIELDS, OtmetkaError, _attr
from .ploshad_vydela import _ispravit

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
