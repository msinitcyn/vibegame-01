# Управление своим магом (задача 2.2) — как pygame-клиент (duel/client_input.py, раскладка «net» из duel/keys.py):
# ходьба — по зажатым клавишам; выстрел, удар, «Жжение земли», ячейки — по нажатию (копятся до отправки команды).
# Артефакт с зарядами (у артефакта в content.json charges > 0): ячейка выбирает его, выстрел тратит заряд.
#
#   controls.setup()                         # один раз: действия в InputMap (физические клавиши)
#   controls.handle(event)                   # из _unhandled_input
#   var cmd = controls.command(me, mouse)    # раз в такт: словарь cmd (нажатия обнуляются)
extends RefCounted

const Settings = preload("res://scripts/settings.gd")
const REACH_FAR := 1e6
const MOUSE := {"left": MOUSE_BUTTON_LEFT, "right": MOUSE_BUTTON_RIGHT, "middle": MOUSE_BUTTON_MIDDLE}
# действие -> клавиши (физические) и кнопки мыши
const DEFAULTS := {
	"up": [KEY_W], "down": [KEY_S], "left": [KEY_A], "right": [KEY_D],
	"fire": [KEY_SPACE, "left"], "melee": [KEY_E, "right"], "burn": [KEY_Q],
	"item1": [KEY_1], "item2": [KEY_2], "item3": [KEY_3], "item4": [KEY_4],
}

var items_info := {}          # content.json items: kind -> {charges, ...}
var armed = null              # [ячейка, артефакт] — выбран зарядный артефакт
var _fire := false
var _melee := false
var _burn := false
var _slot = null


# Раскладка с сохранёнными клавишами: в DEFAULTS первая клавиша действия — физическая, её и меняем;
# мышь (строки "left"/"right") остаётся.
static func load_bindings() -> Dictionary:
	var out := {}
	for action in DEFAULTS:
		var keys: Array = DEFAULTS[action].duplicate()
		var saved = Settings.get_value("keys", action, null)
		if saved is int or saved is float:
			keys[0] = int(saved)
		out[action] = keys
	return out


static func setup(bindings: Dictionary = DEFAULTS) -> void:
	for action in bindings:
		var name: String = "g_" + str(action)
		if InputMap.has_action(name):
			InputMap.erase_action(name)
		InputMap.add_action(name)
		for key in bindings[action]:
			if key is String:
				var mb := InputEventMouseButton.new()
				mb.button_index = MOUSE[key]
				InputMap.action_add_event(name, mb)
			else:
				var ev := InputEventKey.new()
				ev.physical_keycode = key
				InputMap.action_add_event(name, ev)


func handle(event: InputEvent, me: Dictionary) -> void:
	if event.is_echo():
		return
	if event.is_action_pressed("g_fire"):
		var a = _armed_slot(me)
		if a != null:
			_slot = a                     # зарядный артефакт выбран — выстрел тратит его заряд
		else:
			_fire = true
	elif event.is_action_pressed("g_melee"):
		_melee = true
	elif event.is_action_pressed("g_burn"):
		_burn = true
	else:
		for k in 4:
			if event.is_action_pressed("g_item%d" % (k + 1)):
				_slot_press(k, me)


func _slot_press(k: int, me: Dictionary) -> void:
	var items: Array = me.get("items", [])
	var kind = items[k] if k < items.size() else null
	if kind == null:
		armed = null
		return
	if int(items_info.get(kind, {}).get("charges", 0)) > 0:
		armed = [k, kind]
		return
	_slot = k
	armed = null


func _armed_slot(me: Dictionary):
	if armed == null:
		return null
	var items: Array = me.get("items", [])
	if armed[0] >= items.size() or items[armed[0]] != armed[1]:
		armed = null
		return null
	return armed[0]


func move() -> Array:
	var dx := int(Input.is_action_pressed("g_right")) - int(Input.is_action_pressed("g_left"))
	var dy := int(Input.is_action_pressed("g_down")) - int(Input.is_action_pressed("g_up"))
	return [dx, dy]


# me — свой маг из снимка (пусто — ещё нет); mouse — курсор в координатах поля.
func command(me: Dictionary, mouse: Vector2) -> Dictionary:
	var cmd := {"type": "cmd", "move": move(), "fire": _fire, "melee": _melee, "burn": _burn}
	if _slot != null:
		cmd["slot"] = _slot
	if not me.is_empty():
		var from := Vector2(me["x"], me["y"])
		var mirage = me.get("mirage")              # «Мираж»: колдует копия
		if mirage is Array and mirage.size() == 2:
			from = Vector2(mirage[0], mirage[1])
		var to := mouse - from
		cmd["aim"] = to.angle()
		cmd["reach"] = snappedf(to.length(), 0.1)
	_fire = false
	_melee = false
	_burn = false
	_slot = null
	return cmd
