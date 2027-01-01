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
const Perf = preload("res://scripts/app/perf.gd")

var _cache := {}


func _init(files_dir: String, content_json: Dictionary) -> void:
	dir = files_dir
	content = content_json


func bytes(path: String) -> PackedByteArray:
	return FileAccess.get_file_as_bytes(dir + path)


func texture(path: String) -> Texture2D:
	if _cache.has(path):
		return _cache[path]
	var t0 := Time.get_ticks_usec()
	var tex: Texture2D = null
	var data := bytes(path)
	if data.size() > 0:
		var img := Image.new()
		if img.load_png_from_buffer(data) == OK:
			tex = ImageTexture.create_from_image(img)
	_cache[path] = tex
	Perf.loaded(path, Time.get_ticks_usec() - t0)
	return tex


func sound(path: String) -> AudioStream:
	if _cache.has(path):
		return _cache[path]
	var t0 := Time.get_ticks_usec()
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
	Perf.loaded(path, Time.get_ticks_usec() - t0)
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


# Текст по ключу; нет такого ключа в пакете — fallback (а не сам ключ, как у text()).
func text_or(key: String, fallback: String) -> String:
	var s := text(key)
	return fallback if s == key else s


# ------------------------------------------------------------------ герои (content.json: config, heroes)

# Значение конфига пакета; нет ключа — ошибка в журнале.
func cfg(key: String):
	var c := _config()
	if not c.has(key):
		push_error("нет в конфиге: " + key)
	return c.get(key)


func _config() -> Dictionary:
	var c = content.get("config", {})
	return c if c is Dictionary else {}


# Цвет героя (config HERO_COLOR); нет — default.
func hero_color(hero: String, default := Color.WHITE) -> Color:
	var c = _config().get("HERO_COLOR", {}).get(hero)
	if c is Array and c.size() >= 3:
		return Color8(int(c[0]), int(c[1]), int(c[2]))
	return default


# Земля героя без «bg_» (config HERO_LAND: ["bg_lava", …] → "lava"); нет — "".
func hero_ground(hero: String) -> String:
	var land = _config().get("HERO_LAND", {}).get(hero)
	return str(land[0]).trim_prefix("bg_") if land is Array and land.size() > 0 else ""


# Лист спрайтов героя (config HERO_SPRITE); нет — "".
func hero_sprite(hero: String) -> String:
	return str(_config().get("HERO_SPRITE", {}).get(hero, ""))


# Фракция героя (heroes.faction); у основных героев фракция — сам герой.
func faction(hero: String) -> String:
	var f = content.get("heroes", {}).get("faction", {}).get(hero)
	return str(f) if f != null else hero
