# Пакет содержимого сервера (docs/protocol.md, «Пакет содержимого»): скачать то, чего нет, и держать между запусками.
#
#   var pack = Pack.new(); add_child(pack)
#   pack.start("http://host:5561/", "96fcfd97…")    # база — content_url или http://<хост сервера>:<content_port>/
#   pack.progress(done, total)   — ход загрузки (без музыки)
#   pack.core_ready              — всё, кроме музыки, на месте; pack.content — content.json
#   pack.finished                — и музыка тоже
#   pack.failed(why)
#
# Файлы лежат в user://content/files/<путь>; user://content/local.json — какие хеши уже скачаны.
# Качаем только файлы с другим хешем; музыку — последней (без неё играть можно).
extends Node

signal progress(done: int, total: int)
signal core_ready
signal finished
signal failed(why: String)

const ROOT := "user://content"
const PARALLEL := 4
const LAZY := []                    # не качаем заранее: нужное — по запросу (ensure), когда понадобится

var base := ""
var version := ""
var content := {}
var manifest := {}
var local := {}
var queue: Array = []
var core_left := 0
var core_total := 0
var core_done := false
var busy := 0
var _saved_at := 0


func files_dir() -> String:
	return ROOT + "/files/"


func start(base_url: String, ver: String) -> void:
	# Новое подключение (своя партия запускается заново, другой сервер): тот же пакет уже загружен — сразу «готово»
	# (отложенно: подписчик ждёт сигнал после этого вызова); иначе — заново, с чистого счёта.
	if core_done and ver == version:
		base = base_url if base_url.ends_with("/") else base_url + "/"
		core_ready.emit.call_deferred()
		return
	core_done = false
	queue = []
	base = base_url if base_url.ends_with("/") else base_url + "/"
	version = ver
	DirAccess.make_dir_recursive_absolute(files_dir())
	var saved = _read_json(ROOT + "/local.json")
	local = saved if typeof(saved) == TYPE_DICTIONARY else {}
	var cached = _read_json(ROOT + "/manifest.json")
	if typeof(cached) == TYPE_DICTIONARY and cached.get("version") == version:
		_have_manifest(cached)                     # та же версия — манифест не качаем
		return
	_fetch("manifest.json", func(body: PackedByteArray):
		var m = JSON.parse_string(body.get_string_from_utf8())
		if typeof(m) != TYPE_DICTIONARY or not m.has("files"):
			failed.emit("manifest.json не разобрать")
			return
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
		if path.begins_with("music/"):
			music.append(path)
		else:
			core.append(path)
	core.sort()
	music.sort()
	queue = core + music
	core_total = core.size()
	core_left = core.size()
	progress.emit(0, core_total)
	if core_left == 0:
		_core_ready()
	_pump()
	if queue.is_empty() and busy == 0:
		finished.emit()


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
			if not path.begins_with("music/"):
				core_left -= 1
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
		failed.emit("content.json не разобрать")
		return
	content = c
	core_done = true
	core_ready.emit()


func _fetch(rel: String, done: Callable) -> void:
	var req := HTTPRequest.new()
	req.use_threads = OS.get_name() != "Web"
	add_child(req)
	req.request_completed.connect(func(result: int, code: int, _h, body: PackedByteArray):
		req.queue_free()
		if result != HTTPRequest.RESULT_SUCCESS or code != 200:
			failed.emit("%s: ошибка %d / HTTP %d" % [rel, result, code])
			return
		done.call(body))
	var err := req.request(base + rel)
	if err != OK:
		failed.emit("%s: запрос не ушёл (%d)" % [rel, err])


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
