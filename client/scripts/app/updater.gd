# Обновление собранной игры с GitHub Releases — тот же порядок, что у старого pygame-клиента (duel/update.py),
# и те же файлы выпуска: старый клиент по ним однажды ставит себе этот, дальше обновляется уже он.
#
#   выпуск (страница GitHub, последний):  SHA256SUMS
#                                          spellgunners-linux.tar.gz  — spellgunners/spellgunners-linux (игра),
#                                                                       spellgunners/spellgunners-server (сервер
#                                                                       своих партий), install.sh, значок
#                                          spellgunners-setup.exe     — установщик Windows (игра и сервер)
#
# Порядок: check() при запуске (в фоне) → state "available" — в меню кнопка «Update to X» → start() качает файл
# своей системы и сверяет SHA-256 → install():
#   Linux   — достаёт из архива игру и сервер и кладёт их вместо своих (работающий файл заменить можно),
#             запускает новую игру и выходит;
#   Windows — запускает установщик тихо (/SILENT) и выходит: установщик ставит поверх и сам запускает игру.
# Сервера своих партий рядом нет (Linux: старый клиент ставит только файл игры) — check() докачивает его
# из выпуска своей версии (repair), без вопросов: без него не работают 1×1 с ботом и игра вдвоём.
#
# Работает только в собранной игре (не в редакторе, не в браузере) — версия вшита при сборке в
# application/config/version (CI: .github/workflows/release.yml). Проверка с подставным выпуском:
#   игра -- --update-selftest --update-api URL [--update-version 0.0.1] [--update-target ПАПКА]
# — то же, но игра ставится в ПАПКУ (а не вместо себя), без перезапуска; код выхода 0 — всё встало.
extends Node

signal changed                                 # сменилось состояние или доля скачанного — меню перерисует

const REPO := "msinitcyn/vibegame-01"          # как UPDATE_REPO в duel/config/net.py
const API := "https://api.github.com/repos/%s/releases/latest" % REPO
const AGENT := "Spellgunners-updater"          # общий, без данных игрока
const SUMS := "SHA256SUMS"
const LINUX_ASSET := "spellgunners-linux.tar.gz"
const WINDOWS_ASSET := "spellgunners-setup.exe"
const LINUX_GAME := "spellgunners/spellgunners-linux"
const LINUX_SERVER := "spellgunners/spellgunners-server"
const SERVER_FILE := "spellgunners-server"      # рядом с игрой; так его ищет net/local_server.gd
const EXEC_MODE := 493                         # 0755: rwxr-xr-x

# none | checking | available | downloading | verifying | ready | installing | error
var state := "none"
var error := ""                                # что пошло не так (по-английски, для строки в меню)
var latest := ""                               # версия выпуска, на который можно обновиться
var progress := 0.0                            # доля скачанного, 0..1
var repairing := false                         # качаем только сервер своих партий (той же версии)

var version := ""                              # своя версия ("" — не собранная игра: обновлений нет)
var system := ""                               # "linux" | "windows"
var api := API
var target_dir := ""                           # куда ставить на Linux (папка с игрой)
var game_path := ""                            # файл игры на Linux (его заменяем)
var selftest := false

var _assets := {}                              # имя файла выпуска → ссылка
var _file := ""                                # скачанный файл
var _http: HTTPRequest


func _ready() -> void:
	var Dev = load("res://scripts/app/dev.gd")
	selftest = Dev.has("--update-selftest")
	version = Dev.value("--update-version", str(ProjectSettings.get_setting("application/config/version", "")))
	api = Dev.value("--update-api", API)
	system = "windows" if OS.has_feature("windows") else "linux"
	game_path = OS.get_executable_path()
	target_dir = Dev.value("--update-target", game_path.get_base_dir())
	if selftest:
		game_path = target_dir.path_join("spellgunners")
	_http = HTTPRequest.new()
	_http.use_threads = true
	add_child(_http)
	set_process(false)


# Обновлять можно: собранная игра с версией (или проверка с подставным выпуском), не браузер.
func enabled() -> bool:
	if OS.has_feature("web") or version == "" or version == "dev":
		return false
	return selftest or OS.has_feature("template")


# ------------------------------------------------------------------ версии и суммы (чистые, есть тесты)

# 'v0.5.1' → [0, 5, 1]; нечисловые части — 0 (как parse в duel/update.py).
static func parse(v: String) -> Array:
	var out := []
	for p in v.strip_edges().trim_prefix("v").trim_prefix("V").split("."):
		var digits := ""
		for c in p:
			if c < "0" or c > "9":
				break
			digits += c
		out.append(int(digits) if digits != "" else 0)
	while out.size() < 3:
		out.append(0)
	return out


static func is_newer(a: String, b: String) -> bool:
	var x := parse(a)
	var y := parse(b)
	for i in maxi(x.size(), y.size()):
		var p: int = x[i] if i < x.size() else 0
		var q: int = y[i] if i < y.size() else 0
		if p != q:
			return p > q
	return false


# Строки sha256sum: '<hex>  <имя>' (или '*<имя>') → {имя: hex}.
static func parse_sums(text: String) -> Dictionary:
	var out := {}
	for line in text.split("\n"):
		var parts := line.strip_edges().split(" ", false)
		if parts.size() >= 2 and parts[0].length() == 64 and parts[0].is_valid_hex_number():
			out[parts[-1].trim_prefix("*")] = parts[0].to_lower()
	return out


func asset_name() -> String:
	return WINDOWS_ASSET if system == "windows" else LINUX_ASSET


func server_missing() -> bool:
	return system == "linux" and not FileAccess.file_exists(target_dir.path_join(SERVER_FILE))


# ------------------------------------------------------------------ проверка, скачивание, установка

# Узнать последний выпуск (в фоне). Новее своего — "available"; свой, но нет сервера — докачать сервер.
func check() -> void:
	if not enabled() or state in ["checking", "downloading", "verifying", "installing"]:
		return
	_to("checking")
	var res = await _get_text(api, ["Accept: application/vnd.github+json"])
	if res == null:
		_to("none")                                     # нет сети, лимит — работаем дальше
		return
	var data = JSON.parse_string(res)
	if typeof(data) != TYPE_DICTIONARY or not data.has("tag_name"):
		_to("none")
		return
	_assets = {}
	for a in data.get("assets", []):
		_assets[str(a.get("name", ""))] = str(a.get("browser_download_url", ""))
	latest = str(data["tag_name"]).trim_prefix("v").trim_prefix("V")
	if is_newer(latest, version) and _assets.has(asset_name()):
		_to("available")
	elif server_missing() and parse(latest) == parse(version) and _assets.has(LINUX_ASSET):
		repairing = true                                 # своя версия, а сервера своих партий нет
		start()
	else:
		_to("none")


# Скачать файл своей системы и сверить сумму; потом — install().
func start() -> void:
	if state not in ["available", "error", "checking"]:
		return
	progress = 0.0
	error = ""
	_to("downloading")
	var name := asset_name()
	if not _assets.has(SUMS):
		_fail("the release has no checksums")
		return
	var sums_text = await _get_text(_assets[SUMS], [])
	var sums := parse_sums(sums_text if sums_text != null else "")
	if not sums.has(name):
		_fail("the release has no checksum for " + name)
		return
	var dir := OS.get_user_data_dir().path_join("update")
	DirAccess.make_dir_recursive_absolute(dir)
	_file = dir.path_join(name)
	_http.download_file = _file
	_http.timeout = 0.0
	set_process(true)
	var err := _http.request(_assets[name], ["User-Agent: " + AGENT])
	if err != OK:
		set_process(false)
		_http.download_file = ""
		_fail("download did not start")
		return
	var r: Array = await _http.request_completed
	set_process(false)
	_http.download_file = ""
	if r[0] != HTTPRequest.RESULT_SUCCESS or r[1] != 200:
		_fail("download failed (%d / %d)" % [r[0], r[1]])
		return
	_to("verifying")
	if FileAccess.get_sha256(_file) != sums[name]:
		DirAccess.remove_absolute(_file)
		_fail("the download is damaged")
		return
	if repairing:                                        # докачка сервера: ставим сразу, игра остаётся
		repairing = false
		if _put_server():
			_to("none")
		return
	_to("ready")


func _process(_dt: float) -> void:
	var total := _http.get_body_size()
	if total > 0:
		progress = clampf(float(_http.get_downloaded_bytes()) / total, 0.0, 1.0)
		changed.emit()


# Поставить скачанное. Возвращает true, если игре пора выйти (новая уже запущена / ставится).
func install() -> bool:
	if state != "ready":
		return false
	_to("installing")
	if system == "windows":
		var log_path := OS.get_user_data_dir().path_join("update.log")
		var args := ["/SILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/LOG=" + log_path]
		if selftest:                                     # проверка: ставим в папку и ждём конца установки
			var code := OS.execute(_file, args + ["/DIR=" + target_dir])
			if code != 0:
				_fail("setup exited with code %d" % code)
				return false
			return true
		if OS.create_process(_file, args) <= 0:
			_fail("setup did not start")
			return false
		return true
	var dir := _unpack()
	if dir == "":
		return false
	if not _replace(dir.path_join(LINUX_GAME), game_path) or not _replace(dir.path_join(LINUX_SERVER),
			target_dir.path_join(SERVER_FILE)):
		return false
	if not selftest:
		OS.create_process(game_path, OS.get_cmdline_user_args())
	return true


# Только сервер своих партий из архива своей версии (игра остаётся).
func _put_server() -> bool:
	var dir := _unpack()
	return dir != "" and _replace(dir.path_join(LINUX_SERVER), target_dir.path_join(SERVER_FILE))


# Распаковать архив Linux (tar есть на любом Linux) во временную папку; "" — не вышло.
func _unpack() -> String:
	var dir := OS.get_user_data_dir().path_join("update/unpacked")
	_wipe(dir)
	DirAccess.make_dir_recursive_absolute(dir)
	var out := []
	if OS.execute("tar", ["-xzf", _file, "-C", dir], out, true) != 0:
		_fail("cannot unpack the update: " + "".join(out).strip_edges())
		return ""
	return dir


# Положить файл src вместо dst: копия рядом с dst, права на запуск, переименование поверх (атомарно).
func _replace(src: String, dst: String) -> bool:
	if not FileAccess.file_exists(src):
		_fail("the update has no " + src.get_file())
		return false
	DirAccess.make_dir_recursive_absolute(dst.get_base_dir())
	var tmp := dst.get_base_dir().path_join("." + dst.get_file() + ".new")
	if DirAccess.copy_absolute(src, tmp) != OK:
		_fail("cannot write " + tmp)
		return false
	FileAccess.set_unix_permissions(tmp, EXEC_MODE)
	if DirAccess.rename_absolute(tmp, dst) != OK:
		DirAccess.remove_absolute(tmp)
		_fail("cannot replace " + dst)
		return false
	return true


func _wipe(dir: String) -> void:
	if not DirAccess.dir_exists_absolute(dir):
		return
	for f in DirAccess.get_files_at(dir):
		DirAccess.remove_absolute(dir.path_join(f))
	for d in DirAccess.get_directories_at(dir):
		_wipe(dir.path_join(d))
	DirAccess.remove_absolute(dir)


# Текст по ссылке (null — не вышло). Отдельный HTTPRequest: основной может качать файл.
func _get_text(url: String, headers: Array):
	var h := HTTPRequest.new()
	h.timeout = 10.0
	add_child(h)
	var hs := PackedStringArray(["User-Agent: " + AGENT] + headers)
	if h.request(url, hs) != OK:
		h.queue_free()
		return null
	var r: Array = await h.request_completed
	h.queue_free()
	if r[0] != HTTPRequest.RESULT_SUCCESS or r[1] != 200:
		return null
	return (r[3] as PackedByteArray).get_string_from_utf8()


func _fail(why: String) -> void:
	error = why
	repairing = false
	push_warning("update: " + why)
	_to("error")


func _to(s: String) -> void:
	state = s
	changed.emit()


# Строка для меню (по-английски): что с обновлением сейчас; "" — показывать нечего.
func label() -> String:
	match state:
		"available":
			return "Update to %s" % latest
		"downloading":
			return ("Getting the local server… %d%%" if repairing else "Downloading… %d%%") % int(progress * 100)
		"verifying":
			return "Checking the download…"
		"ready", "installing":
			return "Installing…"
		"error":
			return "Update failed: " + error
	return ""
