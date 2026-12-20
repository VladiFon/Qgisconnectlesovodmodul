"""Безопасная публикация полного набора лесосек за одну транзакцию."""
import http.client
import json
import uuid
from urllib import error as urlerror
from urllib import request as urlrequest

LAYER_NAME = "лесосеки_qgis"
_REVISION_PATH = "/api/map/import-layer/revision"
_REPLACE_PATH = "/api/map/import-layer/replace"
_LESNICHESTVA_PATH = "/api/map/lesnichestva"


class PublishError(Exception):
    pass


def _auth_headers(token):
    if not token:
        raise PublishError(
            "Не задан токен сервера «Лесовод» (настройки плагина -> «Токен»)."
        )
    return {"Authorization": f"Bearer {token}"}


# Сервер стоит за Cloudflare, который отвечает 403 "error code: 1010" на
# стандартный User-Agent "Python-urllib/…" — представляемся своим именем.
USER_AGENT = "LesovodBridge/0.2.2 (QGIS plugin)"


def _request(method, url, headers, data=None):
    headers = {"User-Agent": USER_AGENT, "Accept": "application/json", **headers}
    req = urlrequest.Request(url, data=data, method=method, headers=headers)
    try:
        with urlrequest.urlopen(req, timeout=30) as resp:
            return resp.status, resp.read().decode("utf-8", errors="replace")
    except urlerror.HTTPError as exc:
        if exc.code in (404, 405) and url.endswith((_REVISION_PATH, _REPLACE_PATH)):
            raise PublishError("Сервер не поддерживает безопасную замену. Обновите сервер.") from exc
        if exc.code == 409:
            raise PublishError("Слои изменены другим пользователем. Сверьте карту перед повтором.") from exc
        raise PublishError(f"Сервер отклонил запрос (HTTP {exc.code}). Проверьте данные и доступ.") from exc


def fetch_lesnichestva(base_url):
    """{"Оршанское": 3, ...} — справочник сервера (без токена)."""
    status, text = _request("GET", base_url.rstrip("/") + _LESNICHESTVA_PATH, headers={})
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise PublishError(f"Не удалось разобрать список лесничеств: {text[:200]!r}") from exc
    if not isinstance(data, dict):
        raise PublishError(f"Неожиданный формат списка лесничеств: {type(data)}")
    return {str(name): str(num) for name, num in data.items()}


def _norm_name(text):
    text = str(text or "").lower().replace("ё", "е")
    for word in ("лесничество", "лесн.", "лесн"):
        text = text.replace(word, " ")
    return " ".join(text.split())


def group_by_lesnichestvo(features, lesnichestva, override_num=None):
    """Раскладывает лесосеки по номерам лесничеств сервера.
    Возвращает ({num: [features]}, [features без лесничества])."""
    if override_num:
        return {str(override_num): list(features)}, []

    by_name = {_norm_name(name): num for name, num in lesnichestva.items()}
    known_nums = set(lesnichestva.values())
    groups, unknown = {}, []
    for feature in features:
        props = feature.get("properties") or {}
        num = None
        name = _norm_name(props.get("lesnich_text"))
        if name:
            num = by_name.get(name)
            if num is None:
                # "Оршанское лесничество ГЛХУ ..." — ищем название как начало строки
                num = next((n for key, n in by_name.items() if key and name.startswith(key)), None)
        if num is None and props.get("num_lch") not in (None, ""):
            candidate = str(props.get("num_lch")).strip()
            if candidate in known_nums:
                num = candidate
        if num is None:
            unknown.append(feature)
        else:
            groups.setdefault(num, []).append(feature)
    return groups, unknown


# ------------------------------------------------------------- координаты ---

def _coords_look_like_degrees(geometry):
    def walk(c):
        if isinstance(c, (list, tuple)) and c and isinstance(c[0], (int, float)):
            yield c
        elif isinstance(c, (list, tuple)):
            for item in c:
                yield from walk(item)
    for x, y, *_ in walk((geometry or {}).get("coordinates") or []):
        if not (-180 <= x <= 180 and -90 <= y <= 90):
            return False
    return True


def _transformer(epsg):
    from osgeo import osr

    src = osr.SpatialReference()
    if src.ImportFromEPSG(int(epsg)) != 0:
        raise PublishError(f"Неизвестный EPSG: {epsg}")
    dst = osr.SpatialReference()
    dst.ImportFromEPSG(4326)
    for srs in (src, dst):
        if hasattr(srs, "SetAxisMappingStrategy"):  # GDAL 3: порядок x=долгота, y=широта
            srs.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    return osr.CoordinateTransformation(src, dst)


def to_wgs84(features, source_epsg=None):
    """Сервер ждёт GeoJSON в градусах (EPSG:4326). База ГИСлесхоз хранит метры
    (UTM 35N, SRID 32635 прямо в геометрии) — пересчитываем. EPSG из настроек
    плагина важнее SRID из базы; без обоих — понятная ошибка.
    Служебный ключ "srid" из db_reader на сервер не отправляется."""
    transforms = {}
    out = []
    for feature in features:
        srid = feature.get("srid")
        clean = {k: v for k, v in feature.items() if k != "srid"}
        if _coords_look_like_degrees(feature.get("geometry")):
            out.append(clean)
            continue
        epsg = source_epsg or srid
        if not epsg:
            raise PublishError(
                "Координаты лесосек не в градусах (похоже на метры), а система координат в базе не указана. "
                "Укажите в настройках плагина EPSG базы ГИСлесхоз (например, 32635 — UTM 35N) и опубликуйте снова."
            )
        if epsg not in transforms:
            transforms[epsg] = _transformer(epsg)
        from osgeo import ogr

        geom = ogr.CreateGeometryFromJson(json.dumps(feature["geometry"]))
        if geom is None or geom.Transform(transforms[epsg]) != 0:
            raise PublishError("Не удалось преобразовать все контуры.")
        clean["geometry"] = json.loads(geom.ExportToJson())
        out.append(clean)
    return out


_NETWORK = (OSError, http.client.HTTPException)


def _call(method, url, headers, data=None):
    try:
        code, text = _request(method, url, headers, data)
        if code in (404, 405):
            raise PublishError("Обновите сервер для безопасной замены.")
        if code != 200:
            raise PublishError(f"Нет подтверждения публикации (HTTP {code}). Сверьте карту.")
        result = json.loads(text)
        if not isinstance(result, dict):
            raise ValueError
        return result
    except ValueError as exc:
        raise PublishError("Неожиданный ответ сервера. Сверьте карту.") from exc


def revision(base_url, token):
    if not base_url:
        raise PublishError("Укажите адрес сервера.")
    try:
        reply = _call("GET", base_url.rstrip("/") + _REVISION_PATH, _auth_headers(token))
    except _NETWORK as exc:
        raise PublishError("Нет связи с сервером. Отправка не начата.") from exc
    if reply.get("protocol") != 1 or not reply.get("revision"):
        raise PublishError("Обновите сервер для безопасной замены.")
    return reply["revision"]


def publish(base_url, token, features, lesnichestvo_num=None, source_epsg=None, expected=None):
    """Новая команда получает UUID. Повтор при обрыве использует то же тело."""
    if not features:
        raise PublishError("Нельзя публиковать пустой набор.")
    version = expected or revision(base_url, token)
    try:
        catalog = fetch_lesnichestva(base_url)
    except _NETWORK as exc:
        raise PublishError("Не удалось загрузить справочник лесничеств.") from exc
    clean = to_wgs84(features, source_epsg)
    groups, unknown = group_by_lesnichestvo(clean, catalog)
    if unknown or len(clean) != len(features) or not groups:
        raise PublishError("Не все контуры распознаны. Проверьте лесничество каждой записи.")
    if lesnichestvo_num and set(groups) != {str(lesnichestvo_num)}:
        raise PublishError("Лесничество в настройках отличается от исходных данных.")
    operation = str(uuid.uuid4())
    counts = {key: len(items) for key, items in groups.items()}
    try:
        body = json.dumps(dict(operation_id=operation, groups=groups, count=len(features),
                               revision=version), allow_nan=False).encode()
    except (ValueError, TypeError) as exc:
        raise PublishError("Не удалось подготовить все записи GeoJSON.") from exc
    headers = {**_auth_headers(token), "Content-Type": "application/json"}
    for attempt in range(2):
        try:
            reply = _call("POST", base_url.rstrip("/") + _REPLACE_PATH, headers, body)
            break
        except _NETWORK as exc:
            if attempt:
                raise PublishError("Нет подтверждения после повтора. Сверьте карту перед новой отправкой.") from exc
    if (reply.get("operation_id") != operation or reply.get("published") != counts
            or not reply.get("revision")):
        raise PublishError("Сервер не подтвердил весь набор. Сверьте карту.")
    return dict(published=counts, deleted=[], skipped=[], lesnichestva=catalog)
