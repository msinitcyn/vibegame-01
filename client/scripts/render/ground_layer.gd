# Неподвижное на поле: фонтаны, магазины, камни, колонны. Перерисовывается, только когда изменилось.
# Таких узлов два: один впечатан в картинку фона вместе с землёй (field_bg.gd, _stamp), второй лежит в самом поле
# и виден, только пока готовой картинки нет: «Смена земель», первые кадры, сценка без фона.
# Сами рисунки — методы поля (field_view.gd).
#
#   if ground.update(state, heroes): …   # раз в кадр; true — изменилось; heroes — сторона -> герой
extends Node2D

const KINDS := ["rock", "column"]     # препятствия этого слоя; деревья, терновник и стенки живут — их рисует поле

var field                             # field_view.gd
var shops: Array = []
var fountains: Array = []
var obstacles: Array = []             # только KINDS и только видимые
var heroes := {}
var _all = null                       # список препятствий снимка, из которого взяты obstacles
var _seen = null


func _init(f) -> void:
	field = f
	show_behind_parent = true


func update(state: Dictionary, h: Dictionary) -> bool:
	var sh: Array = state.get("shops", [])
	var fo: Array = state.get("fountains", [])
	var ob: Array = state.get("obstacles", [])
	# те же списки, что и в прошлый кадр, — сравнивать содержимое незачем
	if _seen != null and is_same(sh, shops) and is_same(fo, fountains) and is_same(ob, _all) and h == heroes:
		return false
	shops = sh
	fountains = fo
	_all = ob
	heroes = h
	obstacles = ob.filter(func(o): return o["kind"] in KINDS and not o.get("hidden"))
	var mark := hash([sh, fo, obstacles, h])
	if mark == _seen:
		return false
	_seen = mark
	queue_redraw()
	return true


func _draw() -> void:
	if field.units == null:
		return
	for f in fountains:
		field.fx.fountain(self, f)
	for s in shops:
		field._draw_shop(self, s)
	for o in obstacles:
		if o["kind"] == "rock":
			field._draw_rock(self, o, heroes)
		else:
			field._draw_column(self, o)
