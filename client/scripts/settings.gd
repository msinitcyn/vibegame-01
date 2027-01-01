# Настройки игрока между запусками: user://settings.cfg.
#   Settings.get_value("net", "server", "ws://…")    Settings.set_value("net", "server", url)  (сохраняет сразу)
# Аккаунты — по номеру сервера (hello v1: id): {"token": "…", "user": "Имя"} или {"guest": true}.
extends RefCounted

const PATH := "user://settings.cfg"

static var _cfg: ConfigFile = null


static func _load() -> ConfigFile:
	if _cfg == null:
		_cfg = ConfigFile.new()
		_cfg.load(PATH)
	return _cfg


static func get_value(section: String, key: String, default = null):
	return _load().get_value(section, key, default)


static func set_value(section: String, key: String, value) -> void:
	_load().set_value(section, key, value)
	_cfg.save(PATH)


static func account(server_id: String) -> Dictionary:
	var a = get_value("accounts", server_id, {})
	return a if a is Dictionary else {}


static func set_account(server_id: String, value: Dictionary) -> void:
	set_value("accounts", server_id, value)


# Громкость музыки из настроек (0–10) в децибелах; gain — доля (нарастание музыки ролика). 0 — тишина.
# Громкость музыки: уровень 0–10 по кривой MUSIC_CURVE (квадрат: 1 — еле слышно, 5 — фон, 10 — как было),
# MUSIC_TRIM — общий запас под звуки, дБ.
const MUSIC_CURVE := 2.0
const MUSIC_TRIM := -6.0
static func music_db(gain := 1.0) -> float:
	var level := float(get_value("audio", "music", 5))
	return -80.0 if level <= 0 or gain <= 0 else linear_to_db(pow(level / 10.0, MUSIC_CURVE) * gain) + MUSIC_TRIM


# Чёткая картинка (рисовать в полном разрешении окна). По умолчанию — на компьютере да, в браузере нет:
# там слабые видеокарты и холст на весь экран тормозят (main.gd apply_settings).
static func sharp() -> bool:
	return bool(get_value("video", "sharp", OS.get_name() != "Web"))


# Громкость звуков из настроек, 0–10.
const CLEAN_SFX := 10.0       # запись ролика: звуки полностью, музыку кладут потом (ffmpeg)
static func sfx_level() -> float:
	if preload("res://scripts/app/dev.gd").has("--clean"):
		return CLEAN_SFX              # запись ролика в файл: только звуки, музыка — отдельно
	return float(get_value("audio", "sfx", 5))
