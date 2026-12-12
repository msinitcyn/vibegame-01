# Поле партии простыми фигурами (задачи 2.1, 2.3): каждый вид снимка — свой цвет, неизвестные виды —
# серые точки. Настоящая графика заменит это вид за видом (группа 4).
extends Node2D

const TEAM := {"blue": Color(0.51, 0.78, 1.0), "red": Color(1.0, 0.31, 0.31)}
# Цвет и радиус по умолчанию для видов без своего рисования (r из объекта важнее).
const KINDS := {
	"mobs": [Color(0.55, 0.8, 0.35), 12.0],
	"bullets": [Color(1, 1, 0.6), 4.0],
	"mob_shots": [Color(0.7, 1, 0.4), 4.0],
	"rockets": [Color(1, 0.6, 0.2), 6.0],
	"shops": [Color(0.85, 0.7, 0.3), 22.0],
	"fountains": [Color(0.4, 0.7, 1.0), 26.0],
	"supply": [Color(0.9, 0.9, 0.9), 8.0],
	"ammo_packs": [Color(1, 0.85, 0.2), 7.0],
	"artifacts": [Color(0.9, 0.5, 1.0), 8.0],
	"money": [Color(1, 0.84, 0), 5.0],
	"zones": [Color(1, 0.4, 0.2, 0.25), 40.0],
	"smokes": [Color(0.6, 0.6, 0.6, 0.35), 50.0],
	"water": [Color(0.2, 0.4, 1, 0.3), 40.0],
	"ice": [Color(0.7, 0.9, 1, 0.35), 40.0],
	"fire_trail": [Color(1, 0.45, 0.1, 0.5), 8.0],
	"acid": [Color(0.5, 1, 0.2, 0.35), 30.0],
	"summons": [Color(0.8, 0.8, 1.0), 10.0],
	"sentries": [Color(0.9, 0.9, 0.5), 10.0],
	"clones": [Color(0.7, 0.7, 1.0, 0.6), 14.0],
	"stumps": [Color(0.45, 0.3, 0.15), 10.0],
	"holes": [Color(0.05, 0.05, 0.1, 0.8), 20.0],
}

const HUD_H := 84

var state = null
var me = null
var font: Font = ThemeDB.fallback_font


func _draw() -> void:
	if state == null:
		return
	var field: Array = state.get("field", [1000, 640])     # размер поля; координаты — экранные (поле с y=HUD_H)
	draw_rect(Rect2(0, HUD_H, field[0], field[1]), Color(0.16, 0.2, 0.14))
	for kind in state:
		var objs = state[kind]
		if kind == "players" or kind == "obstacles" or typeof(objs) != TYPE_ARRAY:
			continue
		var look: Array = KINDS.get(kind, [Color(0.6, 0.6, 0.6), 4.0])
		for o in objs:
			if typeof(o) != TYPE_DICTIONARY or not o.has("x") or not o.has("y"):
				continue
			var c: Color = look[0]
			if o.get("team") in TEAM and kind != "zones":
				c = TEAM[o["team"]].darkened(0.2)
			var r: float = o["r"] if o.get("r") is float else look[1]
			draw_circle(Vector2(o["x"], o["y"]), r, c)
	for o in state.get("obstacles", []):
		if o.get("hidden"):
			continue
		var p := Vector2(o["x"], o["y"])
		if o.get("len", 0.0) > 0.0:         # стена-отрезок: от start длиной len под углом angle
			var a: float = o["angle"]
			var d := Vector2(cos(a), sin(a))
			draw_line(p + d * o["start"], p + d * (o["start"] + o["len"]), Color(0.55, 0.5, 0.45), o["r"] * 2.0)
		else:
			draw_circle(p, o["r"], Color(0.5, 0.47, 0.42))
	for p in state.get("players", []):
		var pos := Vector2(p["x"], p["y"])
		var c: Color = TEAM.get(p.get("team"), Color.WHITE)
		if p.get("dead") != null:
			draw_arc(pos, p["r"], 0, TAU, 24, c.darkened(0.5), 2.0)
			continue
		draw_circle(pos, p["r"], c)
		if p["id"] == me:
			draw_arc(pos, p["r"] + 3, 0, TAU, 24, Color.WHITE, 2.0)
		var aim: float = p.get("aim", 0.0)
		draw_line(pos, pos + Vector2(cos(aim), sin(aim)) * (p["r"] + 12), Color.WHITE, 2.0)
		var hp: float = float(p.get("hp", 0)) / maxf(float(p.get("max_hp", 1)), 1.0)
		draw_rect(Rect2(pos.x - 18, pos.y - p["r"] - 10, 36, 4), Color(0.2, 0.2, 0.2))
		draw_rect(Rect2(pos.x - 18, pos.y - p["r"] - 10, 36 * clampf(hp, 0, 1), 4), Color(0.3, 1, 0.4))
		draw_string(font, pos + Vector2(-20, p["r"] + 14), str(p.get("hero", "")), HORIZONTAL_ALIGNMENT_LEFT, -1, 11)
