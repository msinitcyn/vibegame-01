# Пакет содержимого сервера (docs/protocol.md, «Пакет содержимого»): скачать то, чего нет, и держать между запусками.
#
#   var pack = Pack.new(); add_child(pack)
#   pack.start("http://host:5561/", "96fcfd97…")    # база — content_url или http://<хост сервера>:<content_port>/
#   pack.start_latest("https://сайт/content/")      # версия неизвестна (сервер ещё не спрашивали) — какая лежит там
#   pack.progress(done, total)   — ход загрузки (без музыки)
#   pack.core_ready              — всё, кроме музыки, на месте; pack.content — content.json
#   pack.finished                — и музыка тоже
#   pack.failed(why)
#
# Файлы лежат в user://content/files/<путь>; user://content/local.json — какие хеши уже скачаны.
# Качаем только файлы с другим хешем; музыку — последней (без неё играть можно), кроме нужной сразу —
# дорожек меню и роликов (core_music манифеста). Не хватает больше половины (первый запуск) — берём архив core.zip целиком.
# Файл не скачался — ещё TRIES - 1 попытки, потом failed.
extends Node

signal progress(done: int, total: int)
signal core_ready
signal finished
signal failed(why: String)

const ROOT := "user://content"
const PARALLEL := 12                # файлов сотни и они мелкие: время уходит на запросы, а не на байты
const TRIES := 3
const LAZY := []                    # не качаем заранее: нужное — по запросу (ensure), когда понадобится

var base := ""
var version := ""
var content := {}
var manifest := {}
var local := {}
var queue: Array = []
var core_left := 0
var core_total := 0
var core_bytes := 0                  # сколько всего качать до core_ready и сколько уже, байт
var core_bytes_done := 0
var _bundle_req: HTTPRequest          # архив качается: сколько уже пришло — полоса загрузки
var core_done := false
var busy := 0
var _run := 0                        # номер загрузки: ответы прошлой (начали заново) не считаем
var _saved_at := 0


func files_dir() -> String:
	return ROOT + "/files/"


func start(base_url: String, ver: String) -> void:
	# Новое подключение (своя партия запускается заново, другой сервер): тот же пакет уже загружен — сразу «готово»
	# (отложенно: подписчик ждёт сигнал после этого вызова); иначе — заново, с чистого счёта.
	# Сервер без своего пакета (сайт: пакет лежит рядом, в /content/) версию не шлёт — в браузере годится уже
	# загруженный с того же сайта (на компьютере пакет мог остаться от другого сервера — там качаем).
	if core_done and (ver == version or (ver == "" and OS.has_feature("web"))):
		base = base_url if base_url.ends_with("/") else base_url + "/"
		core_ready.emit.call_deferred()
		return
	_begin(base_url, ver)
	var cached = _read_json(ROOT + "/manifest.json")
	if typeof(cached) == TYPE_DICTIONARY and cached.get("version") == version:
		_have_manifest(cached)                     # та же версия — манифест не качаем
		return
	_fetch_manifest("manifest.json?" + ver)       # с версией: старый из кеша браузера не подойдёт


func start_latest(base_url: String) -> void:
	_begin(base_url, "")
	_fetch_manifest("manifest.json?t=%d" % int(Time.get_unix_time_from_system()))     # мимо кеша браузера


func _begin(base_url: String, ver: String) -> void:
	_run += 1
	_bundle_req = null
	busy = 0
	_wanted = {}
	core_done = false
	core_bytes = 0
	core_bytes_done = 0
	queue = []
	base = base_url if base_url.ends_with("/") else base_url + "/"
	version = ver
	DirAccess.make_dir_recursive_absolute(files_dir())
	var saved = _read_json(ROOT + "/local.json")
	local = saved if typeof(saved) == TYPE_DICTIONARY else {}


func _fetch_manifest(rel: String) -> void:
	_fetch(rel, func(body: PackedByteArray):
		var m = JSON.parse_string(body.get_string_from_utf8())
		if typeof(m) != TYPE_DICTIONARY or not m.has("files"):
			failed.emit("manifest.json is broken")
			return
		version = str(m.get("version", version))
		_write(ROOT + "/manifest.json", body)
		_have_manifest(m))


func _have_manifest(m: Dictionary) -> void:
	manifest = m
	var files: Dictionary = m["files"]
	var core := []
	var music := []
	for path in files:
		var sha: String = files[path]["sha"]
		if local.get(path) == sha and FileAccess.file_exists(files_dir() + path):
			continue
		if _lazy(path):
			continue
		if _is_later(path):
			music.append(path)
		else:
			core.append(path)
	core.sort()
	music.sort()
	queue = core + music
	core_total = core.size()
	core_left = core.size()
	core_bytes = 0
	core_bytes_done = 0
	for path in core:
		core_bytes += int(files[path].get("size", 0))
	progress.emit(0, core_total)
	if _take_bundle(core):
		return
	if core_left == 0:
		_core_ready()
	_pump()
	if queue.is_empty() and busy == 0:
		finished.emit()


# Музыка — после core_ready, кроме нужной сразу (core_music манифеста: меню и ролики; старый сервер — first_music).
func _is_later(path: String) -> bool:
	return path.begins_with("music/") and not path in manifest.get("core_music", [manifest.get("first_music", "")])


# Не хватает больше половины пакета — один архив вместо сотен запросов. Не вышло — по файлу, как обычно.
func _take_bundle(core: Array) -> bool:
	var b = manifest.get("bundle")
	if not b is Dictionary or core_bytes * 2 < int(b.get("size", 0)):
		return false
	core_bytes = int(b["size"])
	_bundle_req = _fetch(str(b["path"]) + "?" + version, func(body: PackedByteArray):
		_bundle_req = null
		_unpack(body)
		manifest.erase("bundle")                   # второй раз не берём: чего не хватило — по файлу
		_have_manifest(manifest),
		func():
			_bundle_req = null
			manifest.erase("bundle")
			_have_manifest(manifest))
	return true


func _process(_dt: float) -> void:
	if _bundle_req != null and is_instance_valid(_bundle_req):
		core_bytes_done = _bundle_req.get_downloaded_bytes()


func _unpack(body: PackedByteArray) -> void:
	var path := ROOT + "/core.zip"
	_write(path, body)
	var z := ZIPReader.new()
	if z.open(path) == OK:
		var files: Dictionary = manifest["files"]
		for rel in z.get_files():
			if not files.has(rel):
				continue
			var data := z.read_file(rel)
			if data.size() != int(files[rel]["size"]):
				continue
			var full := files_dir() + rel
			DirAccess.make_dir_recursive_absolute(full.get_base_dir())
			_write(full, data)
			local[rel] = files[rel]["sha"]
		z.close()
	DirAccess.remove_absolute(path)
	_save_local()


static func _lazy(path: String) -> bool:
	for p in LAZY:
		if path.begins_with(p):
			return true
	return false


var _wanted := {}                  # путь -> [callable] — ждут докачки по запросу


# Файл по запросу (папки LAZY): уже есть и свежий — done() сразу; иначе скачать и потом done().
func ensure(path: String, done: Callable) -> void:
	var files: Dictionary = manifest.get("files", {})
	if not files.has(path):
		return
	var sha: String = files[path]["sha"]
	if local.get(path) == sha and FileAccess.file_exists(files_dir() + path):
		done.call()
		return
	if _wanted.has(path):
		_wanted[path].append(done)
		return
	_wanted[path] = [done]
	_fetch("files/" + path.uri_encode().replace("%2F", "/") + "?" + sha, func(body: PackedByteArray):
		var full := files_dir() + path
		DirAccess.make_dir_recursive_absolute(full.get_base_dir())
		_write(full, body)
		local[path] = sha
		_save_local()
		for cb in _wanted.get(path, []):
			cb.call()
		_wanted.erase(path))


func _pump() -> void:
	while busy < PARALLEL and not queue.is_empty():
		var path: String = queue.pop_front()
		var sha: String = manifest["files"][path]["sha"]
		busy += 1
		_fetch("files/" + path.uri_encode().replace("%2F", "/") + "?" + sha, func(body: PackedByteArray):
			busy -= 1
			var full := files_dir() + path
			DirAccess.make_dir_recursive_absolute(full.get_base_dir())
			_write(full, body)
			local[path] = sha
			if Time.get_ticks_msec() - _saved_at > 1000:
				_save_local()
			if not _is_later(path):
				core_left -= 1
				core_bytes_done += int(manifest["files"][path].get("size", 0))
				progress.emit(core_total - core_left, core_total)
				if core_left == 0:
					_core_ready()
			if queue.is_empty() and busy == 0:
				_save_local()
				finished.emit()
			else:
				_pump())


func _core_ready() -> void:
	if core_done:
		return
	_save_local()
	var c = _read_json(files_dir() + "content.json")
	if typeof(c) != TYPE_DICTIONARY:
		failed.emit("content.json is broken")
		return
	content = c
	core_done = true
	core_ready.emit()


# Не скачалось: есть bad — зовём его, иначе failed.
func _fetch(rel: String, done: Callable, bad := Callable(), attempt := 1) -> HTTPRequest:
	var run := _run
	var req := HTTPRequest.new()
	req.use_threads = OS.get_name() != "Web"
	add_child(req)
	req.request_completed.connect(func(result: int, code: int, _h, body: PackedByteArray):
		req.queue_free()
		if run != _run:
			return
		if (result != HTTPRequest.RESULT_SUCCESS or code >= 500) and attempt < TRIES:
			var again := _fetch(rel, done, bad, attempt + 1)
			if req == _bundle_req:
				_bundle_req = again
			return
		if result != HTTPRequest.RESULT_SUCCESS or code != 200:
			if bad.is_valid():
				bad.call()
				return
			failed.emit("%s: network error %d / HTTP %d" % [rel.get_slice("?", 0), result, code])
			return
		done.call(body))
	var err := req.request(base + rel)
	if err != OK:
		failed.emit("%s: request failed (%d)" % [rel.get_slice("?", 0), err])
	return req


func _save_local() -> void:
	_saved_at = Time.get_ticks_msec()
	_write(ROOT + "/local.json", JSON.stringify(local).to_utf8_buffer())


static func _write(path: String, data: PackedByteArray) -> void:
	var f := FileAccess.open(path, FileAccess.WRITE)
	if f:
		f.store_buffer(data)


static func _read_json(path: String):
	if not FileAccess.file_exists(path):
		return null
	return JSON.parse_string(FileAccess.get_file_as_string(path))
