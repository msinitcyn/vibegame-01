# «Adventure» (только настольная версия): выбор героя для уровня-лабиринта. Щелчок по герою — main.gd
# start_adventure(hero): свой сервер, комната приключения (duel/server/adventure_room.py), поле.
extends Control

const UI = preload("res://scripts/ui/ui.gd")
const Units = preload("res://scripts/render/units.gd")
const RoomScreen = preload("res://scripts/screens/room_screen.gd")
const TILE := 150.0
const GAP := 14.0
const COLS := 4

var app
var units
var note: Label


func setup(a) -> void:
	app = a
	set_anchors_preset(PRESET_FULL_RECT)


# Стал виден (nav): собрать заново — герои и тексты из пакета.
func build_home() -> void:
	build()


func build() -> void:
	UI.clear(self)
	var box := UI.vbox([UI.label(_t("adventure.title", "Adventure"), 40, UI.TEXT),
		UI.label(_t("adventure.pick", "Choose your mage"), 20, UI.DIM)], 14)
	box.alignment = BoxContainer.ALIGNMENT_CENTER
	var grid := GridContainer.new()
	grid.columns = COLS
	grid.add_theme_constant_override("h_separation", int(GAP))
	grid.add_theme_constant_override("v_separation", int(GAP))
	var heroes: Array = app.assets.content.get("heroes", {}).get("playable", []) if app.assets != null else []
	if not heroes.is_empty():
		units = Units.new(app.assets)
	for hero in heroes:
		var tile := RoomScreen.HeroTile.new()
		tile.units = units
		tile.hero = str(hero)
		tile.sprite = app.assets.hero_sprite(str(hero))
		tile.color = app.assets.hero_color(str(hero), UI.TEXT)
		tile.custom_minimum_size = Vector2(TILE, TILE)
		tile.tooltip_text = _t("hero." + str(hero), str(hero))
		tile.on_click = func(): app.start_adventure(str(hero))
		tile.set_marks(false, false, false, true)
		grid.add_child(tile)
	box.add_child(grid)
	note = UI.label("" if not heroes.is_empty() else "No game data yet — start a 1 vs 1 game once", 16,
		Color8(255, 110, 90))
	box.add_child(note)
	box.add_child(UI.button(_t("replays.leave", "Back"), func(): app.nav.back(), 18))
	box.set_anchors_and_offsets_preset(Control.PRESET_CENTER)
	add_child(box)


func show_note(text: String) -> void:
	if note != null:
		note.text = text


func _unhandled_input(e: InputEvent) -> void:
	if e is InputEventKey and e.pressed and not e.echo and e.keycode == KEY_ESCAPE and is_visible_in_tree():
		app.nav.back()
		get_viewport().set_input_as_handled()


func _t(key: String, fallback: String) -> String:
	if app.assets == null:
		return fallback
	var s: String = app.assets.text(key)
	return fallback if s == key else s
