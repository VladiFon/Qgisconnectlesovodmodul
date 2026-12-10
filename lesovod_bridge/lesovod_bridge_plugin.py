import os

from qgis.core import Qgis, QgsApplication, QgsProject, QgsVectorLayer
from qgis.PyQt.QtCore import Qt, QTimer
from qgis.PyQt.QtGui import QIcon
from qgis.PyQt.QtWidgets import (
    QAction,
    QActionGroup,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMenu,
    QMessageBox,
    QPushButton,
    QToolButton,
    QWidget,
)

from . import (
    db_reader,
    granicy,
    okraska,
    otmetit_lk,
    ploshad_vydela,
    pometki,
    panel,
    privyazat_delyanku,
    publisher,
    rabochee_mesto,
    server_layers,
    settings,
    skryt_klikom,
    tema,
    vydel_celikom,
)
from .chto_zdes import ChtoZdes
from . import pokazat_s_saita
from .export_dialog import ExportDialog
from .settings_dialog import LesovodBridgeSettingsDialog

MENU = "Лесовод-мост"

try:  # строка поиска QGIS с крестиком «очистить»
    from qgis.gui import QgsFilterLineEdit as _PoleVvoda
except ImportError:  # pragma: no cover
    _PoleVvoda = QLineEdit


def _gdal_timeouts():
    """Слои старых проектов, подключённые прямо к URL сервера, QGIS открывает
    сам ещё до плагина. У GDAL по умолчанию ожидание без конца — недоступный
    сервер вешал QGIS намертво. Ставим предел, если его не задали до нас."""
    try:
        from osgeo import gdal
    except ImportError:
        return
    for key, value in (("GDAL_HTTP_CONNECTTIMEOUT", "10"), ("GDAL_HTTP_TIMEOUT", "60")):
        if not gdal.GetConfigOption(key):
            gdal.SetConfigOption(key, value)


def _icon(name):
    path = os.path.join(os.path.dirname(__file__), "icons", name)
    return QIcon(path) if os.path.exists(path) else QIcon()


class LesovodBridgePlugin:
    """Отдельный плагин «Лесовод-мост». Не редактирует и не встраивается
    в плагин ГИСлесхоз — работает рядом, своей панелью инструментов
    «Лесовод-мост» (всё основное — в один щелчок) и меню Модули -> Лесовод-мост."""

    def __init__(self, iface):
        self.iface = iface
        self.toolbar = None
        self.chto_zdes = None
        self.menu_root = None
        self.panel = None
        self.skryt_tool = None
        self.skryt_action = None
        self.poslednee_skrytie = []
        _gdal_timeouts()

    def _action(self, title, handler, icon=None, tip=None, menu=True):
        action = QAction(icon or QIcon(), title, self.iface.mainWindow())
        action.triggered.connect(handler)
        if tip:
            action.setToolTip(tip)
            action.setStatusTip(tip)
        return action  # в меню и на панель действия расставляет initGui по разделам

    def _knopka_s_menyu(self, default, actions, tip, popup=QToolButton.MenuButtonPopup):
        """Кнопка панели: щелчок — основное действие, стрелка — остальные."""
        button = QToolButton(self.toolbar)
        menu = QMenu(button)
        for action in actions:
            menu.addAction(action)
        button.setMenu(menu)
        button.setDefaultAction(default)
        button.setPopupMode(popup)
        button.setToolTip(tip)
        self.toolbar.addWidget(button)
        return button

    def initGui(self):
        self.chto_zdes = ChtoZdes(self.iface)
        # «Показать в QGIS» с сайта (0.10.0): плагин слушает сервер
        self.slushatel = pokazat_s_saita.SlushatelSaita(self.chto_zdes)

        # --- действия (они же — в меню Модули -> Лесовод-мост) -------------
        self.chto_zdes_action = self._action(
            "Что здесь — характеристики участка", self.run_chto_zdes, _icon("chto_zdes.svg"),
            "Что здесь: щёлкните по карте — покажутся характеристики участка лесных культур, делянки, "
            "обмера или метки в этой точке, какой бы слой ни был активным")
        self.chto_zdes_action.setCheckable(True)
        self.ploshad_action = self._action(
            "Площадь делянки по выделам", self.run_ploshad_vydela, _icon("ploshad_vydela.svg"),
            "Сколько гектаров делянка (лесосека) занимает в каждом выделе: щёлкните по делянке Лесовода "
            "или лесосеке ГИСлесхоза, либо выделите лесосеки и нажмите кнопку. Считается по слою «Выдела»")
        self.ploshad_action.setCheckable(True)

        a_kultury = self._action("Лесные культуры по виду", self.run_add_lesokultury, _icon("kultury.svg"),
                                 "Добавить / обновить слой «Лесные культуры» с сервера Лесовода")
        a_del_status = self._action("Делянки по статусу работ", self.run_add_delyanki, _icon("delyanki.svg"),
                                    "Делянки по статусу работ (ожидает / в работе / выполнено)")
        a_del_vid = self._action("Делянки по виду рубки (ССР, УЗ, ПРЖ…)", self.run_add_delyanki_vid,
                                 _icon("delyanki.svg"))
        a_del_gruppa = self._action("Делянки по виду пользования", self.run_add_delyanki_gruppa, _icon("delyanki.svg"))
        a_metki = self._action("Метки рабочих (с фото)", self.run_add_geo_notes,
                               QgsApplication.getThemeIcon("/mActionAddMarker.svg"))
        a_tracks = self._action("Обмеры с телефона", self.run_add_tracks,
                                QgsApplication.getThemeIcon("/mActionMeasureArea.svg"))
        a_proby = self._action("Пробы лесных культур", self.run_add_proby,
                               QgsApplication.getThemeIcon("/mActionAddPolygon.svg"),
                               "Пробные площади, поставленные с телефона (тех. приёмка, инвентаризация 1-го и 3-го года)")
        a_sklady = self._action("Склады ЕГАИС с остатками", self.run_add_sklady,
                                QgsApplication.getThemeIcon("/mActionAddMarker.svg"),
                                "Склады из ЕГАИС точками: сколько леса лежит, где горит срок вывозки")
        a_dorogi = self._action("Лесные дороги", self.run_add_dorogi,
                                QgsApplication.getThemeIcon("/mActionAddPolyline.svg"),
                                "Дороги, нарисованные мастерами в приложении: тип, кто проедет, длина")
        a_sledy = self._action("След с телефона", self.run_add_sledy,
                               QgsApplication.getThemeIcon("/mActionAddPolyline.svg"),
                               "Где прошёл рабочий за смену — только следы, которые он сам сохранил кнопкой")
        a_otmetit = self._action("Отметить выбранное как лесные культуры…", self.run_otmetit_lk, _icon("otmetit.svg"),
                                 "Выделенные полигоны активного слоя (выдел, лесосека) отметить как участок "
                                 "лесных культур в Лесоводе")
        a_delyanka = self._action("Привязать выбранное к делянке…", self.run_privyazat_delyanku,
                                  _icon("delyanka_kontur.svg"),
                                  "Выделенные полигоны активного слоя (лесосека, выдел) привязать как контур к делянке "
                                  "в Лесоводе (новой или уже заведённой). Сам отвод делянок — в модуле ГИСлесхоз")
        a_arhiv = self._action("Архив…", self.run_arhiv_edinyy, _icon("arhiv.svg"),
                               "Убрать с карты, не удаляя: выделены лесосеки ГИСлесхоза или делянки Лесовода — уйдут "
                               "в архив сразу (с карт QGIS и телефона); ничего не выделено — откроется список архива "
                               "с кнопкой «Вернуть»")
        a_pometit = self._action("Лесосеки: в архив / лесные культуры…", self.run_pometit,
                                 QgsApplication.getThemeIcon("/mActionHideSelectedLayers.svg"),
                                 "Выделенные лесосеки (делянки Лесовода, «Лесосеки» ГИСлесхоза, культуры): скрыть с карт "
                                 "QGIS и телефона, вернуть, отметить «лесные культуры» — чтобы не накладывались слоями")
        a_skrytye = self._action("Архив лесосек и правила…", self.run_skrytye,
                                 QgsApplication.getThemeIcon("/mActionShowAllLayers.svg"),
                                 "Правила (закрытые делянки, виды рубок вроде УЗ, старые лесосеки) и список скрытого "
                                 "с кнопкой «Вернуть»")
        self.skryt_action = self._action(
            "В архив кликом по лесосеке", self.run_skryt_klikom,
            QgsApplication.getThemeIcon("/mActionHideSelectedLayers.svg"),
            "Включите и щёлкните по лесосеке (ГИСлесхоз, делянка Лесовода, культуры) — она сразу скроется с карт "
            "QGIS и телефона, без окон. Правый клик — выключить. Вернуть — кнопкой «Вернуть» внизу")
        self.skryt_action.setCheckable(True)
        a_vernut = self._action("Вернуть последнее из архива", self.run_vernut_poslednee,
                                QgsApplication.getThemeIcon("/mActionUndo.svg"),
                                "Вернуть на карты лесосеки, скрытые последним щелчком инструмента «Скрыть лесосеку кликом»")
        self.pryatat_action = self._action("Прятать архивные лесосеки ГИСлесхоза", self.run_pryatat,
                                           QgsApplication.getThemeIcon("/mActionHideAllLayers.svg"),
                                           "Включено — скрытые лесосеки не рисуются и в слое «Лесосеки» ГИСлесхоза "
                                           "(фильтр слоя в проекте, база ГИСлесхоза не меняется). Выключите — увидите все")
        self.pryatat_action.setCheckable(True)
        self.pryatat_action.setChecked(pometki.pryatat())
        a_okr_vid = self._action("Раскрасить «Лесосеки» ГИСлесхоза по виду рубки", self.run_okrasit_gisleshoz_vid,
                                 _icon("okraska.svg"))
        a_okr_gruppa = self._action("Раскрасить «Лесосеки» ГИСлесхоза по виду пользования",
                                    self.run_okrasit_gisleshoz_gruppa, _icon("okraska.svg"))
        a_reload = self._action("Обновить слои Лесовода", self.run_reload,
                                QgsApplication.getThemeIcon("/mActionRefresh.svg"),
                                "Перечитать с сервера все слои Лесовода в проекте")
        a_publish = self._action("Опубликовать в Лесовод", self.run_publish, _icon("publish.svg"),
                                 "Отправить лесосеки из базы ГИСлесхоза на сервер Лесовода")
        a_granicy = self._action("Отправить кварталы и выделы в Лесовод…", self.run_granicy, _icon("granicy.svg"),
                                 "Обновить границы кварталов и выделов на живой карте сайта и в телефонах "
                                 "(после обновления карт в ГИСлесхозе)")
        a_export = self._action("Выгрузить лесосеки в shp…", self.run_export, _icon("shp.svg"),
                                "Выгрузить выбранные лесосеки ГИСлесхоза в shp (текущие изменения)")
        a_settings = self._action("Настройки Лесовод-моста…", self.run_settings,
                                  QgsApplication.getThemeIcon("/mActionOptions.svg"))

        a_slushat = self._action("Показывать в QGIS то, что выбрали на сайте", self.run_slushat, None,
                                 "Кнопка «🗺 Показать в QGIS» у делянки, культур и выдела на сайте приближает "
                                 "эту карту. Снимите галочку, чтобы сайт не двигал карту")
        a_slushat.setCheckable(True)
        a_slushat.setChecked(pokazat_s_saita.vklyucheno())
        self.slushatel.start()

        # --- «Вид QGIS» (0.17.0) -------------------------------------------
        self.vid_action = self._action(
            "Рабочий вид (убрать лишнее)", self.run_rabochiy_vid, QgsApplication.getThemeIcon("/mActionOptions.svg"),
            "Спрятать панели и меню QGIS, которыми лесничий не пользуется (растр, базы данных, веб, браузер, "
            "стили слоя…). Нажмите ещё раз — всё вернётся. Данные и проекты не меняются")
        self.vid_action.setCheckable(True)
        self.vid_action.setChecked(rabochee_mesto.vklyuchen())
        a_poryadok = self._action("Навести порядок в слоях (группы)", self.run_poryadok_sloev, None,
                                  "Разложить слои проекта по группам «Мои делянки», «Лесовод (сервер)», «ГИСлесхоз». "
                                  "Слои не удаляются и не переименовываются")
        self.vid_start_action = self._action("Включать рабочий вид при запуске QGIS", self.run_vid_pri_zapuske, None)
        self.vid_start_action.setCheckable(True)
        self.vid_start_action.setChecked(rabochee_mesto.pri_zapuske())

        # --- цвет окна QGIS (0.18.0): одна тема из списка, «Как в QGIS» — вернуть обычный вид -----------
        self.tema_gruppa = QActionGroup(self.iface.mainWindow())
        self.tema_gruppa.setExclusive(True)
        self.tema_actions = {}
        vybrana = tema.tema()
        for key, nazvanie in [(k, "Цвет окна: " + tema.TEMY[k]["nazvanie"]) for k in tema.PORYADOK] + \
                             [(tema.NET, "Цвет окна: как в QGIS")]:
            action = self._action(nazvanie, lambda _checked=False, k=key: self.run_tema(k), None,
                                  "Перекрасить окно QGIS: меню, заголовки панелей, строку состояния и вкладки. "
                                  "Проекты и данные не меняются; «как в QGIS» возвращает обычный вид")
            action.setCheckable(True)
            action.setChecked(key == vybrana)
            self.tema_gruppa.addAction(action)
            self.tema_actions[key] = action
        self.polnoe_action = self._action("Оформление: поля, кнопки, флажки, вкладки", self.run_polnoe, None,
                                          "Включено — тема меняет и вид самих элементов QGIS (поля ввода, кнопки, "
                                          "флажки, вкладки, панели инструментов). Выключено — только цвета")
        self.polnoe_action.setCheckable(True)
        self.polnoe_action.setChecked(tema.polnoe())
        self.fon_action = self._action("Фон карты в цвет темы", self.run_fon_karty, None,
                                       "Светлый зеленоватый фон карты вместо белого. В проекте не сохраняется")
        self.fon_action.setCheckable(True)
        self.fon_action.setChecked(tema.fon_karty())
        tema_spisok = [self.tema_actions[k] for k in (*tema.PORYADOK, tema.NET)]

        # --- разделы: одни и те же для панели «Лесовод» и для меню ----------
        razdely = [
            ("Смотреть на карте", [self.chto_zdes_action, self.ploshad_action]),
            ("Делянки", [a_delyanka]),
            ("Архив (убрать с карты, не удаляя)", [a_arhiv, self.skryt_action, a_pometit, a_skrytye, a_vernut,
                                                   self.pryatat_action]),
            ("Слои Лесовода", [a_kultury, a_del_status, a_del_vid, a_del_gruppa, a_proby, a_sklady, a_dorogi,
                               a_metki, a_tracks, a_sledy, None, a_reload]),
            ("Окраска и лесные культуры", [a_okr_vid, a_okr_gruppa, None, a_otmetit]),
            ("Вид QGIS", [self.vid_action, a_poryadok, self.vid_start_action, None, *tema_spisok, self.polnoe_action,
                      self.fon_action]),
            ("Сервер и настройки", [a_publish, a_granicy, a_export, None, a_slushat, a_settings]),
        ]

        # --- меню Модули -> Лесовод-мост (по разделам) ----------------------
        self.menu_root = QMenu(MENU, self.iface.mainWindow())
        self.menu_root.setObjectName("LesovodBridgeMenu")
        self.iface.pluginMenu().addMenu(self.menu_root)
        for title, actions in razdely:
            podmenu = self.menu_root.addMenu(title)
            for action in actions:
                if action is None:
                    podmenu.addSeparator()
                else:
                    podmenu.addAction(action)

        # --- панель «Лесовод» справа ----------------------------------------
        self.panel = panel.LesovodPanel(
            razdely, self._status_rows,
            bystrye=[self.chto_zdes_action, self.ploshad_action, None, a_delyanka, a_arhiv, None, a_reload, a_publish],
            poisk=self.chto_zdes.nayti, glavnye={a_publish}, versiya=panel.versiya_plagina(),
            parent=self.iface.mainWindow())
        self.iface.addDockWidget(Qt.RightDockWidgetArea, self.panel)
        try:
            self.iface.mainWindow().tabifyDockWidget(self.chto_zdes.dock, self.panel)
        except Exception:  # noqa: BLE001 — не вышло объединить в вкладки, панель просто будет рядом
            pass
        panel_action = self.panel.toggleViewAction()
        panel_action.setIcon(QIcon(os.path.join(os.path.dirname(__file__), "icon.svg")))
        panel_action.setText("Панель «Лесовод»")
        panel_action.setToolTip("Показать / скрыть панель «Лесовод»: все функции плагина по разделам, с подписями")

        # --- панель инструментов: только то, чем пользуются каждый день -----
        self.toolbar = self.iface.addToolBar(MENU)
        self.toolbar.setObjectName("LesovodBridgeToolbar")
        self.toolbar.setToolTip("Лесовод-мост")

        self.toolbar.addAction(self.chto_zdes_action)
        self.toolbar.addAction(self.ploshad_action)
        self.poisk = _PoleVvoda(self.toolbar)
        self.poisk.setPlaceholderText("кв выд: 35 12")
        self.poisk.setToolTip("Найти квартал / выдел в слоях Лесовода и ГИСлесхоза: «35 12» или «35» и Enter")
        self.poisk.setClearButtonEnabled(True)
        self.poisk.setMaximumWidth(150)
        self.poisk.returnPressed.connect(self.run_nayti)
        self.toolbar.addWidget(self.poisk)
        self.toolbar.addSeparator()

        sloi = QAction(_icon("sloi.svg"), "Слои Лесовода", self.iface.mainWindow())
        self._knopka_s_menyu(sloi, [a_kultury, a_del_status, a_del_vid, a_del_gruppa, a_proby, a_sklady, a_dorogi,
                                    a_metki, a_tracks, a_sledy],
                             "Слои Лесовода: культуры, делянки, пробы, метки рабочих, обмеры с телефона",
                             QToolButton.InstantPopup)
        self.toolbar.addAction(a_reload)
        self.toolbar.addSeparator()

        self.toolbar.addAction(a_delyanka)
        self._knopka_s_menyu(a_arhiv, [a_arhiv, self.skryt_action, a_pometit, a_skrytye, a_vernut,
                                       self.pryatat_action],
                             "Архив: щелчок — в архив выделенное / открыть список; стрелка — в архив кликом по "
                             "лесосеке, вернуть, правила")
        self.toolbar.addSeparator()

        self.toolbar.addAction(panel_action)
        self._knopka_s_menyu(self.vid_action, [self.vid_action, a_poryadok, self.vid_start_action,
                                               *tema_spisok, self.polnoe_action, self.fon_action],
                             "Вид QGIS: щелчок — убрать лишнее / вернуть как было; стрелка — порядок в слоях "
                             "и цвет окна (тёмно-зелёная и другие темы)")
        self.toolbar.addAction(a_settings)

        if rabochee_mesto.pri_zapuske():
            QTimer.singleShot(2000, self._vid_pri_zapuske_primenit)
        if tema.tema() != tema.NET:
            QTimer.singleShot(1500, self._tema_primenit)  # QGIS к этому времени дорисовал своё окно

        QgsProject.instance().readProject.connect(self._proekt_otkryt)
        self._proekt_otkryt()

    def run_slushat(self, checked):
        pokazat_s_saita.zapomnit(checked)
        if checked:
            self.slushatel.start()
        else:
            self.slushatel.stop()

    def unload(self):
        if getattr(self, "slushatel", None):
            self.slushatel.stop()
            self.slushatel = None
        try:
            QgsProject.instance().readProject.disconnect(self._proekt_otkryt)
        except (TypeError, RuntimeError):
            pass
        try:
            tema.snyat(self.iface)  # плагин выключен — окно QGIS возвращается как было (выбор темы остаётся)
        except Exception:  # noqa: BLE001 — выгрузка не должна падать из-за цвета
            pass
        if getattr(self, "menu_root", None) is not None:
            self.iface.pluginMenu().removeAction(self.menu_root.menuAction())
            self.menu_root = None
        if getattr(self, "panel", None) is not None:
            self.iface.removeDockWidget(self.panel)
            self.panel.deleteLater()
            self.panel = None
        if self.skryt_tool is not None:
            self.iface.mapCanvas().unsetMapTool(self.skryt_tool)
            self.skryt_tool = None
        if self.chto_zdes:
            self.chto_zdes.unload()
            self.chto_zdes = None
        if self.toolbar:
            self.iface.mainWindow().removeToolBar(self.toolbar)
            self.toolbar.deleteLater()
            self.toolbar = None

    def run_chto_zdes(self, checked=True):
        if checked:
            self.chto_zdes.vklyuchit(self.chto_zdes_action)
        elif self.iface.mapCanvas().mapTool() is self.chto_zdes.tool:
            self.iface.mapCanvas().unsetMapTool(self.chto_zdes.tool)

    def run_ploshad_vydela(self, checked=True):
        if checked:
            self.chto_zdes.vklyuchit_ploshad(self.ploshad_action)
        elif self.iface.mapCanvas().mapTool() is self.chto_zdes.tool_ploshad:
            self.iface.mapCanvas().unsetMapTool(self.chto_zdes.tool_ploshad)

    def run_nayti(self):
        self.chto_zdes.nayti(self.poisk.text())

    def run_settings(self):
        dialog = LesovodBridgeSettingsDialog(self.iface.mainWindow())
        if dialog.exec_():
            dialog.save()
            self._obnovit_panel()

    def _read_lesoseki(self):
        """Читает лесосеки из базы ГИСлесхоз (только чтение). Возвращает
        (features, read_errors) или None, если чтение не удалось — тогда
        пользователю уже показано сообщение."""
        values = settings.load()

        missing = [
            label
            for key, label in (
                ("db_host", "адрес соединения"),
                ("db_name", "имя базы данных"),
                ("db_user", "имя пользователя"),
                ("db_password", "пароль"),
            )
            if not values[key]
        ]
        if missing:
            QMessageBox.warning(
                self.iface.mainWindow(),
                "Лесовод-мост",
                "Не заполнены настройки подключения к базе ГИСлесхоз: "
                + ", ".join(missing)
                + ".\nОткройте «Лесовод-мост -> Настройки Лесовод-моста…».",
            )
            return None

        try:
            features, read_errors = db_reader.fetch_lesoseki(
                db_host=values["db_host"],
                db_port=values["db_port"],
                db_name=values["db_name"],
                db_user=values["db_user"],
                db_password=values["db_password"],
            )
        except Exception as exc:  # noqa: BLE001 - показываем пользователю любую ошибку чтения
            QMessageBox.critical(
                self.iface.mainWindow(),
                "Лесовод-мост",
                f"Не удалось прочитать базу ГИСлесхоз (только чтение):\n{exc}",
            )
            return None

        if not features:
            QMessageBox.warning(
                self.iface.mainWindow(),
                "Лесовод-мост",
                "В таблице area не нашлось ни одной лесосеки с распознанной геометрией."
                + (("\n\nПредупреждения:\n" + "\n".join(read_errors)) if read_errors else ""),
            )
            return None
        return features, read_errors

    def run_publish(self):
        values = settings.load()
        read = self._read_lesoseki()
        if read is None:
            return
        features, read_errors = read

        try:
            result = publisher.publish(
                base_url=values["lesovod_base_url"],
                token=values["lesovod_token"],
                features=features,
                lesnichestvo_num=values["lesnichestvo_num"] or None,
                source_epsg=values.get("source_epsg") or None,
            )
        except publisher.PublishError as exc:
            QMessageBox.critical(self.iface.mainWindow(), "Лесовод-мост", str(exc))
            return

        names = {num: name for name, num in result["lesnichestva"].items()}
        lines = [f"  {names.get(num, 'лесничество ' + num)}: {count}" for num, count in result["published"].items()]
        message = "Опубликовано лесосек по лесничествам:\n" + "\n".join(lines)
        if result["deleted"]:
            message += f"\n\nСтарых пачек слоя удалено: {len(result['deleted'])}."
        if result["skipped"]:
            message += (
                f"\n\nНе удалось определить лесничество у {len(result['skipped'])} лесосек "
                f"(uid: {', '.join(result['skipped'][:20])}) — они не отправлены. "
                "Если все лесосеки из одного лесничества, укажите его номер в настройках."
            )
        if read_errors:
            message += "\n\nПропущено строк с нераспознанной геометрией:\n" + "\n".join(read_errors)
        QMessageBox.information(self.iface.mainWindow(), "Лесовод-мост", message)

    def run_granicy(self):
        """Кварталы / выделы ГИСлесхоза -> файлы границ живой карты на сервере."""
        values = settings.load()
        if not values["lesovod_base_url"] or not values["lesovod_token"]:
            QMessageBox.warning(self.iface.mainWindow(), "Лесовод-мост",
                                "Не заданы адрес сервера «Лесовод» и токен — «Настройки Лесовод-моста…».")
            return
        dialog = granicy.GranicyDialog(self.iface.mainWindow())
        if dialog.exec_() != dialog.Accepted:
            return
        try:
            zadaniya = [granicy.podgotovit(sloy, layer) for sloy, layer in dialog.vybrannye().items()]
        except granicy.GranicyError as exc:
            QMessageBox.warning(self.iface.mainWindow(), "Лесовод-мост", str(exc))
            return
        base_url, token = values["lesovod_base_url"], values["lesovod_token"]

        def otpravleno(exception, result):
            if exception is not None or result is None:
                text = str(exception) if exception is not None else "отправка отменена"
                QMessageBox.critical(self.iface.mainWindow(), "Лесовод-мост", f"Границы не отправлены: {text}")
                return
            stroki = []
            for paket, otvet in result:
                ostalis = ", ".join(otvet.get("ostavleno_lesnichestv") or {}) or "нет"
                stroki.append(f"{paket['podpis']}: принято {otvet.get('obektov')} шт. "
                              f"(другие лесничества в файле не тронуты: {ostalis})")
            QMessageBox.information(
                self.iface.mainWindow(), "Лесовод-мост",
                "Границы обновлены на сервере — сайт видит их сразу.\n" + "\n".join(stroki)
                + "\n\nТелефоны подтянут сами в течение 12 часов; сразу — Профиль → «Обновить карту».")

        def sobrano(exception, paketi):
            if exception is not None or paketi is None:
                text = str(exception) if exception is not None else "подготовка отменена"
                QMessageBox.critical(self.iface.mainWindow(), "Лесовод-мост", f"Не удалось подготовить границы: {text}")
                return
            pustye = [p["podpis"] for p in paketi if not p["obektov"]]
            if pustye:
                QMessageBox.warning(
                    self.iface.mainWindow(), "Лесовод-мост",
                    f"Не отправляю: в «{', '.join(pustye)}» не нашлось ни одного объекта с известным лесничеством.\n\n"
                    + granicy.svodka(paketi))
                return
            otvet = QMessageBox.question(
                self.iface.mainWindow(), "Лесовод-мост",
                "Отправить в Лесовод? Границы этих лесничеств на сервере заменятся:\n\n" + granicy.svodka(paketi),
                QMessageBox.Yes | QMessageBox.No, QMessageBox.Yes)
            if otvet == QMessageBox.Yes:
                granicy.otpravit_v_fone(paketi, base_url, token, otpravleno)
                self.iface.messageBar().pushInfo("Лесовод-мост", "Отправляю границы в фоне — работать можно")

        granicy.sobrat_v_fone(zadaniya, base_url, sobrano)
        self.iface.messageBar().pushInfo("Лесовод-мост", "Готовлю кварталы и выделы в фоне — работать можно")

    def run_export(self):
        read = self._read_lesoseki()
        if read is None:
            return
        features, read_errors = read
        if read_errors:
            self.iface.messageBar().pushWarning(
                "Лесовод-мост", f"Пропущено лесосек с нераспознанной геометрией: {len(read_errors)}"
            )
        dialog = ExportDialog(
            features, fallback_epsg=settings.load().get("source_epsg") or None, parent=self.iface.mainWindow()
        )
        if dialog.exec_() and dialog.saved_path:
            name = os.path.splitext(os.path.basename(dialog.saved_path))[0]
            self.iface.addVectorLayer(dialog.saved_path, name, "ogr")

    # ------------------------------------------------------ слои с сервера ---

    def _add_server_layer(self, kind, **params):
        """Слой качается в фоне — QGIS не ждёт сервер; появится, когда скачается."""
        values = settings.load()
        title = server_layers.VIDY[kind][1]

        def gotovo(layer, oshibka):
            if oshibka:
                QMessageBox.critical(self.iface.mainWindow(), "Лесовод-мост", oshibka)
                return
            if kind == "geo_notes":
                # подсказки карты показывают фото метки при наведении
                try:
                    self.iface.actionMapTips().setChecked(True)
                except AttributeError:
                    pass
            self.iface.messageBar().pushSuccess("Лесовод-мост", f"Слой «{title}» загружен: {layer.featureCount()} об.")

        try:
            server_layers.dobavit(kind, values["lesovod_base_url"], values["lesovod_token"], gotovo, **params)
        except server_layers.ServerLayerError as exc:
            QMessageBox.critical(self.iface.mainWindow(), "Лесовод-мост", str(exc))
            return
        self.iface.messageBar().pushInfo("Лесовод-мост", f"Загружаю «{title}» с сервера — работать можно, слой появится сам")

    def _lesnichestvo(self):
        return settings.load()["lesnichestvo_num"] or None

    def run_add_geo_notes(self):
        self._add_server_layer("geo_notes")

    def run_add_delyanki(self):
        self._add_server_layer("delyanki_status", lesnichestvo_num=self._lesnichestvo())

    def run_add_delyanki_vid(self):
        self._add_server_layer("delyanki_vid", lesnichestvo_num=self._lesnichestvo())

    def run_add_delyanki_gruppa(self):
        self._add_server_layer("delyanki_gruppa", lesnichestvo_num=self._lesnichestvo())

    def _okrasit_gisleshoz(self, rezhim):
        """Стиль слоя «Лесосеки» ГИСлесхоза (или его выгрузки) по cuttingtyp /
        usetype — только в проекте QGIS, база ГИСлесхоза не меняется."""
        layers = okraska.gisleshoz_lesoseki_layers()
        if not layers:
            QMessageBox.information(
                self.iface.mainWindow(), "Лесовод-мост",
                "В проекте нет слоя лесосек ГИСлесхоза (с полями cuttingtyp / usetype). "
                "Инициализируйте проект в ГИСлесхозе или добавьте слой «Лесосеки».")
            return
        layer = layers[0]
        active = self.iface.activeLayer()
        if len(layers) > 1:
            names = [lr.name() for lr in layers]
            current = names.index(active.name()) if active in layers else 0
            name, ok = QInputDialog.getItem(self.iface.mainWindow(), "Лесовод-мост", "Какой слой раскрасить:",
                                            names, current, False)
            if not ok:
                return
            layer = layers[names.index(name)]
        values = settings.load()
        legendy = okraska.load_legendy(values["lesovod_base_url"], values["lesovod_token"])
        try:
            okraska.okrasit_gisleshoz(layer, rezhim, legendy)
        except ValueError as exc:
            QMessageBox.warning(self.iface.mainWindow(), "Лесовод-мост", str(exc))
            return
        self.iface.layerTreeView().refreshLayerSymbology(layer.id())
        self.iface.messageBar().pushInfo("Лесовод-мост", f"Слой «{layer.name()}» раскрашен, легенда — в панели слоёв")

    def run_okrasit_gisleshoz_vid(self):
        self._okrasit_gisleshoz("vid")

    def run_okrasit_gisleshoz_gruppa(self):
        self._okrasit_gisleshoz("gruppa")

    def run_otmetit_lk(self):
        """Выделенные полигоны активного слоя -> участки лесных культур в «Лесоводе»."""
        layer = self.iface.activeLayer()
        try:
            features = otmetit_lk.vybrannye(layer)
        except otmetit_lk.OtmetkaError as exc:
            QMessageBox.information(self.iface.mainWindow(), "Лесовод-мост", str(exc))
            return
        values = settings.load()
        legendy = okraska.load_legendy(values["lesovod_base_url"], values["lesovod_token"])
        dialog = otmetit_lk.OtmetkaDialog(features, legendy.get("vidy_kultur") or [], self.iface.mainWindow())
        if dialog.exec_() != dialog.Accepted:
            return
        sozdano, ploshad = 0, 0.0
        try:
            for body in dialog.zapisi(layer, values["lesnichestvo_num"]):
                result = otmetit_lk.otpravit(values["lesovod_base_url"], values["lesovod_token"], body)
                sozdano += 1
                ploshad += float(result.get("ploshad_kontura") or 0)
        except otmetit_lk.OtmetkaError as exc:
            QMessageBox.critical(self.iface.mainWindow(), "Лесовод-мост",
                                 f"Отмечено участков: {sozdano}.\n{exc}")
            return
        self._obnovit_sloi(tiho=True)
        self.iface.messageBar().pushSuccess(
            "Лесовод-мост", f"Отмечено как лесные культуры: {sozdano} уч., {ploshad:.2f} га — видно на сайте и в слое «Лесные культуры по виду»")

    # ------------------------------------------------ панель и «Вид QGIS» (0.17.0) ---

    def _obnovit_panel(self):
        if getattr(self, "panel", None) is not None:
            self.panel.obnovit()

    def _est_server(self):
        values = settings.load()
        return bool(values["lesovod_base_url"] and values["lesovod_token"])

    def _status_rows(self):
        """Строки блока «Состояние» на панели: (состояние, текст), состояние — «ok» / «net» / «info»."""
        values = settings.load()
        server = self._est_server()
        baza = all(values[k] for k in ("db_host", "db_name", "db_user", "db_password"))
        return [
            ("ok", "Сервер Лесовода подключён") if server
            else ("net", "Сервер: нет адреса или токена — «Настройки»"),
            ("ok", "База ГИСлесхоза задана") if baza
            else ("net", "База ГИСлесхоза не задана (нужна только для публикации и shp)"),
            ("info", "Отвод делянок — в модуле ГИСлесхоз; сюда они попадают кнопкой «Опубликовать в Лесовод»"),
        ]

    def run_rabochiy_vid(self, checked):
        if checked:
            chislo = rabochee_mesto.primenit(self.iface)
            if self.toolbar is not None:
                self.toolbar.setVisible(True)
            if self.panel is not None:
                self.panel.show()
                self.panel.raise_()
            self.iface.messageBar().pushSuccess(
                "Лесовод-мост",
                f"Рабочий вид включён: убрано панелей и меню — {chislo}. Вернуть как было — та же кнопка «Вид QGIS».")
        else:
            chislo = rabochee_mesto.vernut(self.iface)
            self.iface.messageBar().pushInfo("Лесовод-мост", f"Обычный вид QGIS возвращён: показано панелей и меню — {chislo}")

    def _vid_pri_zapuske_primenit(self):
        if not rabochee_mesto.vklyuchen():
            rabochee_mesto.primenit(self.iface)
        self.vid_action.setChecked(True)

    def run_vid_pri_zapuske(self, checked):
        rabochee_mesto.zapomnit_pri_zapuske(checked)
        self.iface.messageBar().pushInfo(
            "Лесовод-мост",
            "При запуске QGIS рабочий вид будет включаться сам" if checked else "Рабочий вид при запуске включаться не будет")

    def _akcent_paneli(self, key):
        """Выделение на панели «Лесовод» — цветом темы окна (для «как в QGIS» — палитра QGIS)."""
        if self.panel is None:
            return
        colors = tema.TEMY.get(key)
        if colors:
            self.panel.akcent(colors["akcent"], colors["akcent_text"])
        else:
            self.panel.akcent()

    def _tema_primenit(self):
        try:
            tema.primenit(self.iface)
            self._akcent_paneli(tema.tema())
        except Exception as exc:  # noqa: BLE001 — цвет не должен мешать работе QGIS
            self.iface.messageBar().pushWarning("Лесовод-мост", f"Не удалось применить цвет окна: {exc}")

    def run_tema(self, key):
        tema.zapomnit_temu(key)
        try:
            if key == tema.NET:
                tema.snyat(self.iface)
                self._akcent_paneli(key)
                self.iface.messageBar().pushInfo("Лесовод-мост", "Цвет окна: как в QGIS")
            else:
                tema.primenit(self.iface, key)
                self._akcent_paneli(key)
                self.iface.messageBar().pushSuccess(
                    "Лесовод-мост", f"Цвет окна: {tema.TEMY[key]['nazvanie']}. Вернуть — «Цвет окна: как в QGIS»")
        except Exception as exc:  # noqa: BLE001
            self.iface.messageBar().pushWarning("Лесовод-мост", f"Не удалось сменить цвет окна: {exc}")

    def run_polnoe(self, checked):
        tema.zapomnit_polnoe(checked)
        if tema.tema() == tema.NET:
            self.iface.messageBar().pushInfo(
                "Лесовод-мост", "Выбрано «как в QGIS» — оформление включится вместе с любой цветовой темой окна")
            return
        self._tema_primenit()

    def run_fon_karty(self, checked):
        tema.zapomnit_fon_karty(checked)
        try:
            tema.obnovit_fon(self.iface)
        except Exception as exc:  # noqa: BLE001
            self.iface.messageBar().pushWarning("Лесовод-мост", f"Не удалось сменить фон карты: {exc}")

    def run_poryadok_sloev(self):
        itog = rabochee_mesto.uporyadochit_sloi()
        if not itog:
            self.iface.messageBar().pushInfo("Лесовод-мост", "Подходящих слоёв для группировки в проекте не нашлось")
            return
        if not any(itog.values()):
            self.iface.messageBar().pushInfo("Лесовод-мост", "Слои уже разложены по группам")
            return
        text = ", ".join(f"«{g}»: перенесено {n}" for g, n in itog.items())
        self.iface.messageBar().pushSuccess("Лесовод-мост", f"Слои разложены по группам — {text}. Сохраните проект")

    # ------------------------------------------------------- единый «Архив» ---

    def run_arhiv_edinyy(self):
        """Одна кнопка «Архив»: выделенные лесосеки — сразу в архив, иначе — список архива с «Вернуть»."""
        layer = self.iface.activeLayer()
        if isinstance(layer, QgsVectorLayer) and layer.selectedFeatureCount():
            try:
                istochnik, klyuchi, opisaniya = pometki.vybrannye(layer)
            except pometki.PometkiError:
                pass  # выделено не то (не лесосеки) — покажем список архива
            else:
                self._arhiv_vydelennyh(layer, istochnik, klyuchi, opisaniya)
                return
        if not self._est_server():
            QMessageBox.information(self.iface.mainWindow(), "Лесовод-мост",
                                    "Не заполнены адрес и токен сервера «Лесовод» — откройте «Настройки».")
            return
        self.run_skrytye()

    def _arhiv_vydelennyh(self, layer, istochnik, klyuchi, opisaniya):
        if not self._est_server():
            QMessageBox.information(self.iface.mainWindow(), "Лесовод-мост",
                                    "Не заполнены адрес и токен сервера «Лесовод» — в архив отправлять некуда.\n"
                                    "Откройте «Лесовод-мост -> Настройки Лесовод-моста…».")
            return
        otvet = QMessageBox.question(
            self.iface.mainWindow(), "Лесовод-мост",
            f"В архив: {len(klyuchi)} (слой «{layer.name()}»).\n\n"
            "Они пропадут с карт QGIS и телефона (в телефоне — после «Обновить карту»). Ничего не удаляется, "
            "вернуть можно в любой момент: «Архив» без выделения — список с кнопкой «Вернуть».",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.Yes)
        if otvet != QMessageBox.Yes:
            return
        self._skryt_spisok([{"istochnik": istochnik, "klyuch": k, "opisanie": opisaniya[k]} for k in klyuchi])
        layer.removeSelection()

    def run_privyazat_delyanku(self):
        """Выделенные полигоны -> контуры делянок в «Лесоводе» (новая делянка или уже заведённая)."""
        layer = self.iface.activeLayer()
        try:
            features = otmetit_lk.vybrannye(layer)
        except otmetit_lk.OtmetkaError as exc:
            QMessageBox.information(self.iface.mainWindow(), "Лесовод-мост", str(exc))
            return
        values = settings.load()
        if not values["lesovod_base_url"] or not values["lesovod_token"]:
            QMessageBox.warning(self.iface.mainWindow(), "Лесовод-мост",
                                "Не заданы адрес сервера «Лесовод» и токен — «Настройки Лесовод-моста…».")
            return
        legendy = okraska.load_legendy(values["lesovod_base_url"], values["lesovod_token"])
        stroki = [privyazat_delyanku.stroka_iz_obekta(f, legendy, values["lesnichestvo_num"]) for f in features]
        vlozhennye = [[] for _ in features]
        try:
            if layer.id() == ploshad_vydela.sloy_vydelov().id():
                vlozhennye = [vydel_celikom.najti_vlozhennye(layer, f) for f in features]
        except ploshad_vydela.PloshadError:
            pass  # слоя «Выдела» нет — вложенные искать негде
        dialog = privyazat_delyanku.PrivyazkaDialog(stroki, legendy, values["lesovod_base_url"],
                                                    values["lesovod_token"], self.iface.mainWindow(),
                                                    vlozhennye=vlozhennye)
        if dialog.exec_() != dialog.Accepted:
            return
        privyazano, novyh, preduprezhdeniya = 0, 0, []
        obshaya_delyanka = None
        try:
            for body, novaya in dialog.zapisi(layer):
                if novaya and dialog.odnoy.isChecked() and obshaya_delyanka is not None:
                    body["delyanka_id"] = obshaya_delyanka
                result = privyazat_delyanku.otpravit(values["lesovod_base_url"], values["lesovod_token"], body)
                if novaya:
                    novyh += 1
                    obshaya_delyanka = obshaya_delyanka or result.get("delyanka_id")
                else:
                    privyazano += 1
                if result.get("warning"):
                    preduprezhdeniya.append(f"кв. {body['kvartal']} выд. {body['vydel']}: {result['warning']}")
        except otmetit_lk.OtmetkaError as exc:
            QMessageBox.critical(self.iface.mainWindow(), "Лесовод-мост",
                                 f"Привязано: {privyazano}, новых: {novyh}.\n{exc}")
            return
        self._obnovit_sloi(tiho=True)
        text = f"Контуров привязано к делянкам: {privyazano}, новых делянок/выделов: {novyh} — видно на сайте, " \
               "в приложении и в слое «Делянки»"
        if preduprezhdeniya:
            QMessageBox.warning(self.iface.mainWindow(), "Лесовод-мост",
                                text + ".\n\nПроверьте площадь:\n" + "\n".join(preduprezhdeniya))
        else:
            self.iface.messageBar().pushSuccess("Лесовод-мост", text)

    def run_add_lesokultury(self):
        self._add_server_layer("lesokultury", lesnichestvo_num=self._lesnichestvo())

    def run_add_tracks(self):
        self._add_server_layer("tracks")

    def run_add_proby(self):
        self._add_server_layer("proby")

    def run_add_sklady(self):
        self._add_server_layer("sklady_egais")

    def run_add_dorogi(self):
        self._add_server_layer("dorogi")

    def run_add_sledy(self):
        self._add_server_layer("sledy")

    def _obnovit_sloi(self, tiho=False):
        """Перекачать слои Лесовода в фоне. tiho — без сообщения «начал»."""
        values = settings.load()

        def gotovo(obnovleno, oshibki):
            if oshibki:
                spisok = "; ".join(f"«{server_layers.VIDY[k][1]}»: {t}" for k, t in oshibki.items())
                self.iface.messageBar().pushWarning(
                    "Лесовод-мост", f"Не обновлены слои {spisok}. На карте — последняя скачанная копия.")
            if obnovleno:
                self.iface.messageBar().pushSuccess("Лесовод-мост", f"Слои Лесовода обновлены: {obnovleno}")

        count = server_layers.reload_all(values["lesovod_base_url"], values["lesovod_token"], gotovo)
        if not tiho:
            self.iface.messageBar().pushInfo(
                "Лесовод-мост", f"Обновляю слоёв: {count} — в фоне, работать можно" if count else "Слоёв Лесовода в проекте нет")
        return count

    def run_reload(self):
        self._obnovit_sloi()
        self._pometki_v_fone(tiho=True)

    # ------------------------------------------- пометки лесосек (0.13.0) ---

    def _pometki_v_fone(self, tiho=False):
        """Скачать пометки и применить к слою «Лесосеки» ГИСлесхоза (фильтр
        скрытых + накладка «🌲 Лесосеки на культурах»)."""
        if not any(pometki.eto_gisleshoz(lr) for lr in okraska.gisleshoz_lesoseki_layers()):
            return
        values = settings.load()
        if not values["lesovod_base_url"] or not values["lesovod_token"]:
            return

        def gotovo(dannye, legendy, oshibka):
            if oshibka:
                if not tiho:
                    self.iface.messageBar().pushWarning("Лесовод-мост", f"Пометки лесосек не загружены: {oshibka}")
                return
            try:
                itog = pometki.obnovit_gisleshoz(dannye, legendy, pometki.pryatat())
            except Exception as exc:  # noqa: BLE001 — показать, а не уронить QGIS
                self.iface.messageBar().pushWarning("Лесовод-мост", f"Не удалось применить пометки: {exc}")
                return
            if itog and not tiho:
                text = "; ".join(f"«{n}»: скрыто {s}, на культурах {k}" for n, s, k in itog)
                self.iface.messageBar().pushSuccess("Лесовод-мост", text)

        pometki.zagruzit_v_fone(values["lesovod_base_url"], values["lesovod_token"], gotovo)

    def run_pometit(self):
        layer = self.iface.activeLayer()
        try:
            istochnik, klyuchi, opisaniya = pometki.vybrannye(layer)
        except pometki.PometkiError as exc:
            QMessageBox.information(self.iface.mainWindow(), "Лесовод-мост", str(exc))
            return
        nazvaniya = [n for n, _b in pometki.DEYSTVIYA]
        chto, ok = QInputDialog.getItem(
            self.iface.mainWindow(), "Лесовод-мост",
            f"Выделено лесосек: {len(klyuchi)} (слой «{layer.name()}»).\nЧто сделать?", nazvaniya, 0, False)
        if not ok:
            return
        body = {"istochnik": istochnik, "klyuchi": klyuchi, "opisaniya": opisaniya,
                **dict(pometki.DEYSTVIYA)[chto]}
        values = settings.load()
        try:
            result = pometki.otpravit(values["lesovod_base_url"], values["lesovod_token"], body)
        except pometki.PometkiError as exc:
            QMessageBox.critical(self.iface.mainWindow(), "Лесовод-мост", str(exc))
            return
        layer.removeSelection()
        self._obnovit_sloi(tiho=True)
        self._pometki_v_fone(tiho=True)
        self.iface.messageBar().pushSuccess(
            "Лесовод-мост", f"{chto}: {result.get('izmeneno', len(klyuchi))} — в QGIS и в телефоне (после обновления карты)")

    # ------------------------------------ скрытие лесосек кликом (0.16.0) ----

    def run_skryt_klikom(self, checked=True):
        canvas = self.iface.mapCanvas()
        if not checked:
            if self.skryt_tool is not None and canvas.mapTool() is self.skryt_tool:
                canvas.unsetMapTool(self.skryt_tool)
            return
        values = settings.load()
        if not values["lesovod_base_url"] or not values["lesovod_token"]:
            QMessageBox.information(self.iface.mainWindow(), "Лесовод-мост",
                                    "Не заполнены адрес и токен сервера «Лесовод» — скрывать некуда.\n"
                                    "Откройте «Лесовод-мост -> Настройки Лесовод-моста…».")
            self.skryt_action.setChecked(False)
            return
        if self.skryt_tool is None:
            self.skryt_tool = skryt_klikom.SkrytKlikTool(canvas)
            self.skryt_tool.setAction(self.skryt_action)
            self.skryt_tool.najdeno.connect(self._skryt_najdeno)
        canvas.setMapTool(self.skryt_tool)
        self.iface.messageBar().pushInfo(
            "Лесовод-мост",
            "Щёлкните по лесосеке — она скроется с карт QGIS и телефона. Правый клик — выключить")

    def _skryt_najdeno(self, kandidaty):
        if not kandidaty:
            self.iface.messageBar().pushInfo("Лесовод-мост", "Под курсором лесосеки нет — щёлкните по контуру")
            return
        if len(kandidaty) == 1:
            vybrannye = kandidaty
        else:
            dialog = skryt_klikom.VyborDialog(kandidaty, self.iface.mainWindow())
            if not dialog.exec_():
                return
            vybrannye = dialog.vybrannye()
            if not vybrannye:
                return
        self._skryt_spisok(vybrannye)

    def _skryt_spisok(self, spisok):
        values = settings.load()
        po_ist = {}
        for k in spisok:
            po_ist.setdefault(k["istochnik"], {"klyuchi": [], "opisaniya": {}})
            po_ist[k["istochnik"]]["klyuchi"].append(k["klyuch"])
            po_ist[k["istochnik"]]["opisaniya"][k["klyuch"]] = k["opisanie"]
        skryto = 0
        try:
            for istochnik, dannye in po_ist.items():
                result = pometki.otpravit(values["lesovod_base_url"], values["lesovod_token"],
                                          {"istochnik": istochnik, **dannye, "skryta": True})
                skryto += result.get("izmeneno", len(dannye["klyuchi"]))
        except pometki.PometkiError as exc:
            QMessageBox.critical(self.iface.mainWindow(), "Лесовод-мост", str(exc))
            self._pometki_v_fone(tiho=True)
            return
        self.poslednee_skrytie = [{"istochnik": k["istochnik"], "klyuch": k["klyuch"],
                                   "opisanie": k["opisanie"]} for k in spisok]
        self._obnovit_sloi(tiho=True)
        self._pometki_v_fone(tiho=True)
        self._pokazat_vernut(f"В архиве (убрано с карт QGIS и телефона): {skryto or len(spisok)}. Ничего не удалено")

    def _pokazat_vernut(self, text):
        bar = self.iface.messageBar()
        widget = bar.createMessage("Лесовод-мост", text)
        knopka = QPushButton("Вернуть", widget)
        knopka.clicked.connect(self.run_vernut_poslednee)
        widget.layout().addWidget(knopka)
        bar.pushWidget(widget, Qgis.Info, 20)

    def run_vernut_poslednee(self):
        if not self.poslednee_skrytie:
            self.iface.messageBar().pushInfo("Лесовод-мост", "Возвращать нечего: кликом пока ничего не скрывали")
            return
        values = settings.load()
        po_ist = {}
        for p in self.poslednee_skrytie:
            po_ist.setdefault(p["istochnik"], {"klyuchi": [], "opisaniya": {}})
            po_ist[p["istochnik"]]["klyuchi"].append(p["klyuch"])
            po_ist[p["istochnik"]]["opisaniya"][p["klyuch"]] = p["opisanie"]
        try:
            for istochnik, dannye in po_ist.items():
                pometki.otpravit(values["lesovod_base_url"], values["lesovod_token"],
                                 {"istochnik": istochnik, **dannye, "skryta": False})
        except pometki.PometkiError as exc:
            QMessageBox.critical(self.iface.mainWindow(), "Лесовод-мост", str(exc))
            return
        self.poslednee_skrytie = []
        self._obnovit_sloi(tiho=True)
        self._pometki_v_fone(tiho=True)
        self.iface.messageBar().pushSuccess("Лесовод-мост", "Лесосеки возвращены из архива на карты QGIS и телефона")

    def run_skrytye(self):
        values = settings.load()
        try:
            dannye = pometki.zagruzit(values["lesovod_base_url"], values["lesovod_token"], svezhie=True)
        except pometki.PometkiError as exc:
            QMessageBox.critical(self.iface.mainWindow(), "Лесовод-мост", str(exc))
            return
        dialog = pometki.SkrytyeDialog(dannye, values["lesovod_base_url"], values["lesovod_token"],
                                       self.iface.mainWindow())
        dialog.exec_()
        if dialog.izmeneno:
            self._obnovit_sloi(tiho=True)
            self._pometki_v_fone()

    def run_pryatat(self, checked):
        pometki.zapomnit_pryatat(checked)
        if checked:
            self._pometki_v_fone()
        else:
            for layer in okraska.gisleshoz_lesoseki_layers():
                if pometki.eto_gisleshoz(layer):
                    pometki.snyat_s_gisleshoz(layer)
            self._pometki_v_fone(tiho=True)
            self.iface.messageBar().pushInfo("Лесовод-мост", "Лесосеки ГИСлесхоза показаны все, включая скрытые")

    def _proekt_otkryt(self, *_args):
        """Проект со слоями старой версии (подключены прямо к URL — из-за этого
        QGIS и вис) или с потерянной локальной копией — перевести на копию."""
        if server_layers.nuzhno_perevesti():
            self._obnovit_sloi(tiho=True)
        # слой ГИСлесхоза мог прийти без нашего фильтра — применить пометки в фоне
        from qgis.PyQt.QtCore import QTimer

        QTimer.singleShot(1500, lambda: self._pometki_v_fone(tiho=True))
        # после чтения проекта QGIS ставит фон карты из проекта — вернуть цвет темы
        QTimer.singleShot(800, lambda: tema.obnovit_fon(self.iface) if tema.tema() != tema.NET else None)
