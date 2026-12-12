# «Как играть»: основы из текстов игры (basic.* — как duel/ui/menus.py: help_text) и управление.
# Полная справка со сценками артефактов и героев — задачи 5.1–5.2.
extends Control

const UI = preload("res://scripts/ui/ui.gd")

var app


func setup(a) -> void:
	app = a
	set_anchors_preset(PRESET_FULL_RECT)


func build() -> void:
	UI.clear(self)
	var box := UI.vbox([UI.label(_t("menu.help", "How to play"), 32, UI.ACCENT)], 10)
	if app.assets != null:
		var cfg: Dictionary = app.assets.content.get("config", {})
		var args := {"cd": _num(cfg.get("SHOT_COOLDOWN", 0)), "melee": _num(cfg.get("MELEE_DAMAGE", 0)),
			"melee_cd": _num(cfg.get("MELEE_COOLDOWN", 0)), "dps": _num(cfg.get("FOE_LAND_DPS", 0))}
		for kind in ["walk", "shoot", "melee", "foe_land"]:
			box.add_child(UI.label(app.assets.text("basic." + kind), 20, UI.ACCENT))
			var l := UI.label(app.assets.text_args("basic.%s_help" % kind, args), 15)
			l.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
			l.custom_minimum_size = Vector2(900, 0)
			box.add_child(l)
	else:
		box.add_child(UI.label("WASD — walk, mouse — aim, Space / left button — shoot, E / right button — sword, Q — land burn, 1–4 — artifacts", 16))
	box.add_child(UI.button(_t("settings.back", "Back"), func(): app.open_menu(), 20))
	var scroll := ScrollContainer.new()
	scroll.position = Vector2(40, 30)
	scroll.size = Vector2(930, 670)
	scroll.add_child(box)
	add_child(scroll)


static func _num(x) -> String:
	var f := float(x)
	return str(int(f)) if f == int(f) else str(snappedf(f, 0.01))


func _t(key: String, fallback: String) -> String:
	if app.assets == null:
		return fallback
	var s: String = app.assets.text(key)
	return fallback if s == key else s
