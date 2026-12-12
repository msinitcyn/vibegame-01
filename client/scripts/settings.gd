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
