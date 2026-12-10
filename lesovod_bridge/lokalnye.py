"""
Свои делянки только в QGIS и архив делянок (0.15.0).

Режим «Только QGIS» (включён по умолчанию): «Отвести выдел целиком…» и
«Привязать выбранное к делянке…» никуда не отправляют контур — он
сохраняется в слой «Мои делянки (QGIS)». Это файл GeoPackage в папке
профиля QGIS (``…/profiles/<профиль>/lesovod_bridge/moi_delyanki.gpkg``),
поэтому делянки не пропадают при закрытии проекта и видны во всех проектах
этого профиля. Лесовод и база ГИСлесхоза не затрагиваются.

Архив: делянка получает статус «arhiv» и пропадает с карты (фильтр слоя
``status <> 'arhiv'``) — но не удаляется, её можно вернуть. Галочка
«Показывать архив на карте» включает архивные делянки обратно серым пунктиром.
"""

import datetime
import os

from qgis.core import (
    QgsApplication,
    QgsCategorizedSymbolRenderer,
    QgsCoordinateReferenceSystem,
    QgsCoordinateTransform,
    QgsDistanceArea,
    QgsFeature,
    QgsFeatureRequest,
    QgsFillSymbol,
    QgsGeometry,
    QgsPalLayerSettings,
    QgsProject,
    QgsRendererCategory,
    QgsSettings,
    QgsTextBufferSettings,
    QgsTextFormat,
    QgsVectorLayer,
    QgsVectorLayerSimpleLabeling,
)
from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtGui import QColor
from qgis.PyQt.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

KIND = "lokalnye_delyanki"
KIND_PROPERTY = "lesovod_bridge/kind"  # тот же признак, что у слоёв Лесовода (server_layers)
TITLE = "Мои делянки (QGIS)"
FILE = "moi_delyanki.gpkg"
TABLE = "moi_delyanki"

STATUS_AKTIVNA = "aktivna"
STATUS_ARHIV = "arhiv"

_TOLKO_QGIS_KEY = "LesovodBridge/tolko_qgis"
_POKAZAT_ARHIV_KEY = "LesovodBridge/pokazat_arhiv"

# (имя поля, подпись в таблице атрибутов, строка ли)
FIELDS = [
    ("nazvanie", "Название", True),
    ("kvartal", "Квартал", True),
    ("vydel", "Выдел", True),
    ("lesnichestvo", "Лесничество", True),
    ("nomer", "№ лесосеки", True),
    ("vid_rubki", "Вид рубки", True),
    ("ploshad_ga", "Площадь, га", False),
    ("status", "Статус (aktivna / arhiv)", True),
    ("sozdana", "Создана", True),
    ("v_arhive", "В архиве с", True),
    ("vyrezano", "Вырезано (вложенные выдела)", True),
]


class LokalnyeError(Exception):
    pass


# ------------------------------------------------------------ настройки --

def tolko_qgis():
    return QgsSettings().value(_TOLKO_QGIS_KEY, True, type=bool)


def zapomnit_tolko_qgis(value):
    QgsSettings().setValue(_TOLKO_QGIS_KEY, bool(value))


def pokazat_arhiv():
    return QgsSettings().value(_POKAZAT_ARHIV_KEY, False, type=bool)


def zapomnit_pokazat_arhiv(value):
    QgsSettings().setValue(_POKAZAT_ARHIV_KEY, bool(value))


# ----------------------------------------------------------------- файл --

def put_k_faylu():
    papka = os.path.join(QgsApplication.qgisSettingsDirPath(), "lesovod_bridge")
    os.makedirs(papka, exist_ok=True)
    return os.path.join(papka, FILE)


def _uri():
    return f"{put_k_faylu()}|layername={TABLE}"


def sozdat_fayl():
    """Пустой GeoPackage со слоем MultiPolygon в EPSG:4326, если файла ещё нет."""
    path = put_k_faylu()
    if os.path.exists(path):
        return path
    from osgeo import ogr, osr

    srs = osr.SpatialReference()
    srs.ImportFromEPSG(4326)
    try:
        srs.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)  # GDAL 3: x = долгота
    except AttributeError:
        pass
    ds = ogr.GetDriverByName("GPKG").CreateDataSource(path)
    if ds is None:
        raise LokalnyeError(f"Не удалось создать файл {path} — проверьте, что в папку профиля QGIS можно писать.")
    layer = ds.CreateLayer(TABLE, srs, ogr.wkbMultiPolygon, ["SPATIAL_INDEX=YES"])
    for name, _alias, is_text in FIELDS:
        layer.CreateField(ogr.FieldDefn(name, ogr.OFTString if is_text else ogr.OFTReal))
    ds = None  # закрыть и сбросить на диск
    return path


def est_dannye():
    return os.path.exists(put_k_faylu()) and bool(vse_delyanki())


# ------------------------------------------------------------------ слой --

def najti_sloy():
    for layer in QgsProject.instance().mapLayers().values():
        if isinstance(layer, QgsVectorLayer) and layer.customProperty(KIND_PROPERTY) == KIND:
            return layer
    return None


def eto_lokalnyy(layer):
    return isinstance(layer, QgsVectorLayer) and layer.customProperty(KIND_PROPERTY) == KIND


def sloy_ili_novyy():
    """Слой «Мои делянки (QGIS)» из проекта; нет — подключить файл профиля."""
    layer = najti_sloy()
    if layer is not None:
        return layer
    sozdat_fayl()
    layer = QgsVectorLayer(_uri(), TITLE, "ogr")
    if not layer.isValid():
        raise LokalnyeError("QGIS не смог открыть файл «Мои делянки»: " + put_k_faylu())
    layer.setCustomProperty(KIND_PROPERTY, KIND)  # до добавления в проект, как у слоёв Лесовода
    for name, alias, _is_text in FIELDS:
        layer.setFieldAlias(layer.fields().indexOf(name), alias)
    ostylit(layer)
    primenit_filtr(layer)
    QgsProject.instance().addMapLayer(layer)
    return layer


def ostylit(layer):
    aktivna = QgsFillSymbol.createSimple({"color": "46,125,50,70", "outline_color": "#1b5e20", "outline_width": "0.8"})
    arhiv = QgsFillSymbol.createSimple({"color": "158,158,158,40", "outline_color": "#757575",
                                        "outline_width": "0.5", "outline_style": "dash"})
    layer.setRenderer(QgsCategorizedSymbolRenderer("status", [
        QgsRendererCategory(STATUS_AKTIVNA, aktivna, "На карте"),
        QgsRendererCategory(STATUS_ARHIV, arhiv, "В архиве"),
    ]))
    settings = QgsPalLayerSettings()
    settings.fieldName = "coalesce(\"nazvanie\", '') || ' · ' || format_number(coalesce(\"ploshad_ga\", 0), 2) || ' га'"
    settings.isExpression = True
    text_format = QgsTextFormat()
    text_format.setSize(9)
    text_format.setColor(QColor("#000000"))
    buffer = QgsTextBufferSettings()
    buffer.setEnabled(True)
    buffer.setSize(1)
    buffer.setColor(QColor("#ffffff"))
    text_format.setBuffer(buffer)
    settings.setFormat(text_format)
    layer.setLabeling(QgsVectorLayerSimpleLabeling(settings))
    layer.setLabelsEnabled(True)
    layer.triggerRepaint()


def primenit_filtr(layer):
    """Архивные делянки скрыть с карты (или показать, если включена галочка)."""
    filtr = "" if pokazat_arhiv() else f"(\"status\" IS NULL OR \"status\" <> '{STATUS_ARHIV}')"
    if layer.subsetString() != filtr:
        layer.setSubsetString(filtr)
    layer.triggerRepaint()


def obnovit(layer):
    """Подхватить изменения файла (их сделал другой экземпляр слоя) и перерисовать."""
    layer.dataProvider().reloadData()
    primenit_filtr(layer)
    layer.triggerRepaint()


# ------------------------------------------------------- данные делянок --

def _s(feature, name):
    value = feature[name]
    return "" if value is None or str(value) == "NULL" else str(value)


def _f(feature, name):
    try:
        return float(feature[name])
    except (TypeError, ValueError):
        return 0.0


def vse_delyanki():
    """Все делянки файла, включая архивные (читаем свой экземпляр слоя без фильтра):
    [{fid, nazvanie, kvartal, vydel, ploshad_ga, status}]."""
    layer = QgsVectorLayer(_uri(), "tmp", "ogr")
    if not layer.isValid():
        return []
    out = []
    request = QgsFeatureRequest().setFlags(QgsFeatureRequest.NoGeometry)
    for f in layer.getFeatures(request):
        out.append({
            "fid": f.id(),
            "nazvanie": _s(f, "nazvanie"),
            "kvartal": _s(f, "kvartal"),
            "vydel": _s(f, "vydel"),
            "ploshad_ga": _f(f, "ploshad_ga"),
            "status": _s(f, "status") or STATUS_AKTIVNA,
        })
    out.sort(key=lambda d: (d["status"] == STATUS_ARHIV, d["kvartal"], d["vydel"], d["nazvanie"]))
    return out


def ploshad_ga(geom):
    """Площадь геометрии в EPSG:4326, га (по эллипсоиду WGS84)."""
    area = QgsDistanceArea()
    area.setSourceCrs(QgsCoordinateReferenceSystem("EPSG:4326"), QgsProject.instance().transformContext())
    area.setEllipsoid("WGS84")
    return area.measureArea(geom) / 10000.0


def dobavit(layer, zapisi):
    """zapisi: [{nazvanie, kvartal, vydel, lesnichestvo, nomer, vid_rubki, vyrezano,
    geom — QgsGeometry в EPSG:4326}] -> [(название, га)]."""
    fields = layer.fields()
    segodnya = datetime.date.today().isoformat()
    features, itog = [], []
    for z in zapisi:
        geom = QgsGeometry(z["geom"])
        if geom.isEmpty():
            raise LokalnyeError(f"У делянки «{z['nazvanie']}» пустой контур.")
        if not geom.isMultipart():
            geom.convertToMultiType()
        ga = round(ploshad_ga(geom), 4)
        f = QgsFeature(fields)
        f.setGeometry(geom)
        znacheniya = {
            "nazvanie": z["nazvanie"], "kvartal": z["kvartal"], "vydel": z["vydel"],
            "lesnichestvo": z.get("lesnichestvo") or "", "nomer": z.get("nomer") or "",
            "vid_rubki": z.get("vid_rubki") or "", "ploshad_ga": ga, "status": STATUS_AKTIVNA,
            "sozdana": segodnya, "v_arhive": "", "vyrezano": z.get("vyrezano") or "",
        }
        for name, value in znacheniya.items():
            f.setAttribute(fields.indexOf(name), value)
        features.append(f)
        itog.append((z["nazvanie"], ga))
    ok, _added = layer.dataProvider().addFeatures(features)
    if not ok:
        raise LokalnyeError("Не удалось записать делянки в файл «Мои делянки».")
    layer.updateExtents()
    obnovit(layer)
    return itog


def ustanovit_status(fids, status):
    """Отправить делянки в архив (STATUS_ARHIV) или вернуть (STATUS_AKTIVNA)."""
    if not fids:
        return 0
    layer = QgsVectorLayer(_uri(), "tmp", "ogr")
    if not layer.isValid():
        raise LokalnyeError("Файл «Мои делянки» не открывается: " + put_k_faylu())
    i_status, i_data = layer.fields().indexOf("status"), layer.fields().indexOf("v_arhive")
    data = datetime.date.today().isoformat() if status == STATUS_ARHIV else ""
    izmeneniya = {int(fid): {i_status: status, i_data: data} for fid in fids}
    if not layer.dataProvider().changeAttributeValues(izmeneniya):
        raise LokalnyeError("Не удалось изменить статус делянок в файле «Мои делянки».")
    return len(izmeneniya)


def granitsy_v_sk_karty(fids, canvas):
    """Общая рамка делянок (в системе координат карты) или None."""
    layer = QgsVectorLayer(_uri(), "tmp", "ogr")
    if not layer.isValid():
        return None
    nuzhnye = {int(x) for x in fids}
    ramka = None
    for f in layer.getFeatures():
        if f.id() in nuzhnye and f.hasGeometry():
            box = f.geometry().boundingBox()
            if ramka is None:
                ramka = box
            else:
                ramka.combineExtentWith(box)
    if ramka is None:
        return None
    perevod = QgsCoordinateTransform(layer.crs(), canvas.mapSettings().destinationCrs(), QgsProject.instance())
    return perevod.transformBoundingBox(ramka)


# --------------------------------------------------------------- диалог --

class ArhivDialog(QDialog):
    """«Архив делянок»: отметьте делянки галочками -> «В архив» / «Вернуть из архива».
    Делянки, выделенные на карте, отмечены сразу."""

    COL_GALKA, COL_NAZVANIE, COL_KV, COL_VD, COL_GA, COL_STATUS = range(6)

    def __init__(self, canvas, layer, parent=None):
        super().__init__(parent)
        self.canvas, self.layer = canvas, layer
        self.izmeneno = False
        self._predvybor = {int(x) for x in layer.selectedFeatureIds()}
        self.setWindowTitle("Архив делянок (только QGIS)")
        self.resize(820, 520)
        root = QVBoxLayout(self)
        root.addWidget(QLabel(
            "Делянка «в архиве» пропадает с карты QGIS, но не удаляется — её можно вернуть.\n"
            "Отметьте галочками нужные делянки (выделенные на карте уже отмечены) и нажмите кнопку.\n"
            "В Лесовод ничего не отправляется."))

        verh = QHBoxLayout()
        verh.addWidget(QLabel("Показать в списке:"))
        self.filtr = QComboBox()
        self.filtr.addItem("Все", None)
        self.filtr.addItem("Только на карте", STATUS_AKTIVNA)
        self.filtr.addItem("Только в архиве", STATUS_ARHIV)
        self.filtr.currentIndexChanged.connect(self._zapolnit)
        verh.addWidget(self.filtr)
        verh.addStretch(1)
        self.b_vydelennye = QPushButton("Отметить выделенные на карте")
        self.b_vydelennye.clicked.connect(self._otmetit_vydelennye)
        verh.addWidget(self.b_vydelennye)
        self.b_snyat = QPushButton("Снять все галочки")
        self.b_snyat.clicked.connect(self._snyat_vse)
        verh.addWidget(self.b_snyat)
        root.addLayout(verh)

        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(["", "Название", "Кв.", "Выд.", "Площадь, га", "Где"])
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionMode(QAbstractItemView.NoSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(self.COL_NAZVANIE, QHeaderView.Stretch)
        self.table.setColumnWidth(self.COL_GALKA, 30)
        self.table.itemClicked.connect(self._klik)
        root.addWidget(self.table)

        knopki = QHBoxLayout()
        self.b_arhiv = QPushButton("📦 В архив отмеченные")
        self.b_arhiv.clicked.connect(lambda: self._izmenit(STATUS_ARHIV))
        knopki.addWidget(self.b_arhiv)
        self.b_vernut = QPushButton("↩ Вернуть из архива отмеченные")
        self.b_vernut.clicked.connect(lambda: self._izmenit(STATUS_AKTIVNA))
        knopki.addWidget(self.b_vernut)
        self.b_priblizit = QPushButton("🔍 Приблизить к отмеченным")
        self.b_priblizit.clicked.connect(self._priblizit)
        knopki.addWidget(self.b_priblizit)
        knopki.addStretch(1)
        root.addLayout(knopki)

        self.pokazat = QCheckBox("Показывать архивные делянки на карте (серым пунктиром)")
        self.pokazat.setChecked(pokazat_arhiv())
        self.pokazat.toggled.connect(self._pokazat_izmeneno)
        root.addWidget(self.pokazat)

        self.itog = QLabel("")
        self.itog.setWordWrap(True)
        root.addWidget(self.itog)
        root.addWidget(QLabel(f"Файл делянок: {put_k_faylu()}"))

        zakryt = QPushButton("Закрыть")
        zakryt.clicked.connect(self.accept)
        niz = QHBoxLayout()
        niz.addStretch(1)
        niz.addWidget(zakryt)
        root.addLayout(niz)

        self._pervyy = True
        self._zapolnit()

    # --- таблица ---

    def _otmechennye(self):
        out = set()
        for row in range(self.table.rowCount()):
            item = self.table.item(row, self.COL_GALKA)
            if item is not None and item.checkState() == Qt.Checked:
                out.add(int(item.data(Qt.UserRole)))
        return out

    def _zapolnit(self, *_args):
        if self._pervyy:
            otmecheno, self._pervyy = set(self._predvybor), False
        else:
            otmecheno = self._otmechennye()
        rezhim = self.filtr.currentData()
        stroki = [d for d in vse_delyanki() if rezhim is None or d["status"] == rezhim]
        self.table.setRowCount(len(stroki))
        for row, d in enumerate(stroki):
            galka = QTableWidgetItem("")
            galka.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled)
            galka.setCheckState(Qt.Checked if d["fid"] in otmecheno else Qt.Unchecked)
            galka.setData(Qt.UserRole, d["fid"])
            self.table.setItem(row, self.COL_GALKA, galka)
            v_arhive = d["status"] == STATUS_ARHIV
            tekst = [d["nazvanie"], d["kvartal"], d["vydel"], f"{d['ploshad_ga']:.2f}",
                     "В архиве" if v_arhive else "На карте"]
            for col, t in enumerate(tekst, start=1):
                item = QTableWidgetItem(t)
                item.setFlags(Qt.ItemIsEnabled)
                if v_arhive:
                    item.setForeground(QColor("#757575"))
                self.table.setItem(row, col, item)
        self._podschet()

    def _klik(self, item):
        """Щелчок по любой ячейке строки переключает галочку."""
        if item.column() == self.COL_GALKA:
            self._podschet()
            return
        galka = self.table.item(item.row(), self.COL_GALKA)
        galka.setCheckState(Qt.Unchecked if galka.checkState() == Qt.Checked else Qt.Checked)
        self._podschet()

    def _podschet(self):
        n = len(self._otmechennye())
        self.itog.setText(f"Отмечено: {n}. Всего в списке: {self.table.rowCount()}." if n else
                          f"Ничего не отмечено. Всего в списке: {self.table.rowCount()}.")

    def _otmetit_vydelennye(self):
        vydeleny = {int(x) for x in self.layer.selectedFeatureIds()}
        for row in range(self.table.rowCount()):
            galka = self.table.item(row, self.COL_GALKA)
            if int(galka.data(Qt.UserRole)) in vydeleny:
                galka.setCheckState(Qt.Checked)
        self._podschet()
        if not vydeleny:
            self.itog.setText("На карте ничего не выделено — выделите делянки на слое «Мои делянки (QGIS)».")

    def _snyat_vse(self):
        for row in range(self.table.rowCount()):
            self.table.item(row, self.COL_GALKA).setCheckState(Qt.Unchecked)
        self._podschet()

    # --- действия ---

    def _izmenit(self, status):
        fids = self._otmechennye()
        if not fids:
            self.itog.setText("Сначала отметьте делянки галочками.")
            return
        try:
            n = ustanovit_status(fids, status)
        except LokalnyeError as exc:
            self.itog.setText(str(exc))
            return
        self.izmeneno = True
        obnovit(self.layer)
        self.layer.removeSelection()
        self._zapolnit()
        if status == STATUS_ARHIV:
            gde = "теперь серым пунктиром" if pokazat_arhiv() else "с карты убраны"
            self.itog.setText(f"В архив отправлено: {n} ({gde}). Вернуть — «Вернуть из архива».")
        else:
            self.itog.setText(f"Возвращено на карту: {n}.")

    def _priblizit(self):
        fids = self._otmechennye()
        ramka = granitsy_v_sk_karty(fids, self.canvas) if fids else None
        if ramka is None:
            self.itog.setText("Отметьте делянки галочками — приближу карту к ним.")
            return
        ramka.scale(1.2)
        self.canvas.setExtent(ramka)
        self.canvas.refresh()

    def _pokazat_izmeneno(self, state):
        zapomnit_pokazat_arhiv(state)
        primenit_filtr(self.layer)
        self.izmeneno = True
