# Ресурсы из пакета содержимого во время работы (без импорта в редакторе): картинки, звуки, шрифты, тексты.
#
#   var assets = Assets.new(pack.files_dir(), pack.content)
#   assets.texture("icons/lasso.png")   assets.sound("sounds/bear.mp3")   assets.font("fonts/DejaVuSansCondensed.ttf")
#   assets.text("menu.play")            # язык игрока; нет перевода — английский; нет ключа — сам ключ
# Всё кэшируется по пути; нет файла — null (картинка/звук), вызывающий рисует запасной вид.
extends RefCounted

var dir := ""
var content := {}
var lang := "en"
var _cache := {}


func _init(files_dir: String, content_json: Dictionary) -> void:
	dir = files_dir
	content = content_json


func bytes(path: String) -> PackedByteArray:
	return FileAccess.get_file_as_bytes(dir + path)


# Забыть закэшированное (файл только что докачан — см. Pack.ensure).
func forget(path: String) -> void:
	_cache.erase(path)


func texture(path: String) -> Texture2D:
	if _cache.has(path):
		return _cache[path]
	var tex: Texture2D = null
	var data := bytes(path)
	if data.size() > 0:
		var img := Image.new()
		if img.load_png_from_buffer(data) == OK:
			tex = ImageTexture.create_from_image(img)
	_cache[path] = tex
	return tex


func sound(path: String) -> AudioStream:
	if _cache.has(path):
		return _cache[path]
	var data := bytes(path)
	var s: AudioStream = null
	if data.size() > 0:
		match path.get_extension().to_lower():
			"mp3":
				var mp3 := AudioStreamMP3.new()
				mp3.data = data
				s = mp3
			"ogg":
				s = AudioStreamOggVorbis.load_from_buffer(data)
			"wav":
				s = AudioStreamWAV.load_from_buffer(data)
	_cache[path] = s
	return s


func font(path: String) -> Font:
	if _cache.has(path):
		return _cache[path]
	var f: FontFile = null
	var data := bytes(path)
	if data.size() > 0:
		f = FontFile.new()
		f.data = data
	_cache[path] = f
	return f


func text(key: String) -> String:
	var mine := _lang_texts(lang)
	if mine.has(key):
		return mine[key]
	return _lang_texts("en").get(key, key)


# Имя и описание артефакта — готовые, с числами игры (content.json: texts.<язык>.item / help).
func item_name(kind: String) -> String:
	return _item_text("item", kind)


func item_help(kind: String) -> String:
	return _item_text("help", kind)


func _item_text(part: String, kind: String) -> String:
	var texts: Dictionary = content.get("texts", {})
	var mine: Dictionary = texts.get(lang, {}).get(part, {})
	if mine.has(kind):
		return mine[kind]
	return texts.get("en", {}).get(part, {}).get(kind, kind)


# Надписи интерфейса — lang/<язык>.json пакета.
func _lang_texts(code: String) -> Dictionary:
	var key := "lang:" + code
	if not _cache.has(key):
		var d = JSON.parse_string(bytes("lang/%s.json" % code).get_string_from_utf8())
		_cache[key] = d if typeof(d) == TYPE_DICTIONARY else {}
	return _cache[key]


# Текст с подстановками {имя}: text_args("hint.x", {"n": 3})
func text_args(key: String, args: Dictionary) -> String:
	return text(key).format(args)
