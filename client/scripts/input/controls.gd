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
	"fire": [KEY_SPACE, "left"], "melee": [KEY_F, "right"], "burn": [KEY_Q], "shop": [KEY_E],
	"item1": [KEY_1], "item2": [KEY_2], "item3": [KEY_3], "item4": [KEY_4],
	"potion1": [KEY_5], "potion2": [KEY_6],       # банки лечения и маны — свои ячейки 4 и 5
	"self": [KEY_C],                              # выбрать себя: снять выбор призванных (щелчки — снова только магу)
}

# Правая раскладка за одним компьютером: стрелки, Enter, RShift, RCtrl, 9/0/-/= — без мыши.

var items_info := {}          # content.json items: kind -> {charges, ...}
var summons: Array = []       # призванные из снимка (play_screen кладёт перед handle): «Ледяной аватар» уже стоит?
var armed = null              # [ячейка, артефакт] — выбран зарядный артефакт
var _fire := false
var _held := false             # атака нажата на поле (не в магазине/панели) и ещё не отпущена — луч держится
var _melee := false
var _burn := false
var _slot = null
var swap = null                       # [из ячейки, в ячейку] — перетащили артефакт мышью; уходит с ближайшей командой
var shop_toggle := false     # нажата клавиша магазина (открыть/закрыть) — забирает play_screen.gd
var _aim_reset := false        # R2: прицел на соперника
var _last_move := Vector2.ZERO
var prefix := "g_"            # действия InputMap: g_ — раскладка с мышью (хотсит)
var pad := -1                 # >=0: место слушает только этот геймпад, без InputMap
var move_aim := false         # прицел по движению (раскладка без мыши, геймпад)


# У действия две ячейки — основная и запасная (экран клавиш: две колонки). В ячейке клавиша (физический код),
# кнопка мыши ("left" | "right" | "middle") или ничего (null). Сохранено: [keys] действие — основная,
# [keys2] действие — запасная: код клавиши, имя кнопки мыши или "none"; нет записи (-1, "") — как в DEFAULTS.
# Прежняя настройка [mouse] действие (кнопка мыши) читается как запасная, пока [keys2] не задана.
const SLOT_SECTIONS := ["keys", "keys2"]


static func _decode(v):
	if v is int or v is float:
		return int(v) if int(v) > 0 else -1
	var s := str(v)
	if s == "none":
		return null
	return s if MOUSE.has(s) else -1          # -1 — не задано


static func slots(action: String) -> Array:
	var d: Array = DEFAULTS.get(action, [])
	var out := []
	for i in 2:
		var v = _decode(Settings.get_value(SLOT_SECTIONS[i], action, -1))
		if i == 1 and typeof(v) == TYPE_INT and v == -1:
			var m := str(Settings.get_value("mouse", action, ""))
			if m != "":
				v = _decode(m)
		if typeof(v) == TYPE_INT and v == -1:
			v = d[i] if i < d.size() else null
		out.append(v)
	return out


static func set_slot(action: String, i: int, value) -> void:
	Settings.set_value(SLOT_SECTIONS[i], action, "none" if value == null else value)


static func reset_action(action: String) -> void:
	for sec in SLOT_SECTIONS:
		Settings.set_value(sec, action, -1)
	Settings.set_value("mouse", action, "")


static func load_bindings() -> Dictionary:
	var out := {}
	for action in DEFAULTS:
		out[action] = slots(action).filter(func(k): return k != null)
	return out


# Кнопка мыши действия сейчас ("" — нет).
static func mouse_of(action: String) -> String:
	for k in load_bindings().get(action, []):
		if k is String:
			return k
	return ""


# Рамка выбора своих призванных (настройка [mouse] select): модификатор + кнопка.
const SELECT_CHOICES := ["ctrl+left", "shift+left", "alt+left", "right", "middle"]
const SELECT_DEFAULT := "ctrl+left"


static func select_binding() -> String:
	var s := str(Settings.get_value("mouse", "select", SELECT_DEFAULT))
	return s if s in SELECT_CHOICES else SELECT_DEFAULT


# Нажатие/отпускание кнопки рамки? (для отпускания модификатор не нужен — его могли уже отпустить)
static func is_select(e: InputEventMouseButton, press: bool) -> bool:
	var parts := select_binding().split("+")
	if e.button_index != MOUSE[parts[-1]]:
		return false
	if not press or parts.size() == 1:
		return true
	match parts[0]:
		"ctrl": return e.ctrl_pressed
		"shift": return e.shift_pressed
		"alt": return e.alt_pressed
	return false


static func setup(prefix := "g_", bindings: Dictionary = DEFAULTS) -> void:
	for action in bindings:
		var name: String = prefix + str(action)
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
	# Геймпад: левый стик и крестовина — ходьба, правый стик — прицел (читается в command),
	# RB — выстрел, LB/L2 — удар, X/Y/B/A — ячейки, R2 — прицел на соперника.
	InputMap.action_set_deadzone(prefix + "up", 0.45)
	InputMap.action_set_deadzone(prefix + "down", 0.45)
	InputMap.action_set_deadzone(prefix + "left", 0.45)
	InputMap.action_set_deadzone(prefix + "right", 0.45)
	if not InputMap.has_action(prefix + "aim_reset"):
		InputMap.add_action(prefix + "aim_reset")
	if prefix == "g_":
		_joy_axis("g_up", JOY_AXIS_LEFT_Y, -1.0)
		_joy_axis("g_down", JOY_AXIS_LEFT_Y, 1.0)
		_joy_axis("g_left", JOY_AXIS_LEFT_X, -1.0)
		_joy_axis("g_right", JOY_AXIS_LEFT_X, 1.0)
		_joy_button("g_up", JOY_BUTTON_DPAD_UP)
		_joy_button("g_down", JOY_BUTTON_DPAD_DOWN)
		_joy_button("g_left", JOY_BUTTON_DPAD_LEFT)
		_joy_button("g_right", JOY_BUTTON_DPAD_RIGHT)
		_joy_button("g_fire", JOY_BUTTON_RIGHT_SHOULDER)
		_joy_button("g_melee", JOY_BUTTON_LEFT_SHOULDER)
		_joy_axis("g_melee", JOY_AXIS_TRIGGER_LEFT, 1.0)
		for i in 4:
			_joy_button("g_item%d" % (i + 1), [JOY_BUTTON_X, JOY_BUTTON_Y, JOY_BUTTON_B, JOY_BUTTON_A][i])
		_joy_axis("g_aim_reset", JOY_AXIS_TRIGGER_RIGHT, 1.0)


static func _joy_button(action: String, button: int) -> void:
	var ev := InputEventJoypadButton.new()
	ev.button_index = button
	InputMap.action_add_event(action, ev)


static func _joy_axis(action: String, axis: int, value: float) -> void:
	var ev := InputEventJoypadMotion.new()
	ev.axis = axis
	ev.axis_value = value
	InputMap.action_add_event(action, ev)


func handle(event: InputEvent, me: Dictionary) -> void:
	if event.is_echo():
		return
	if pad >= 0:
		if event is InputEventJoypadButton and event.device == pad and event.pressed:
			match event.button_index:
				JOY_BUTTON_RIGHT_SHOULDER: _fire = true
				JOY_BUTTON_LEFT_SHOULDER: _melee = true
				JOY_BUTTON_X: press_slot(0, me)
				JOY_BUTTON_Y: press_slot(1, me)
				JOY_BUTTON_B: press_slot(2, me)
				JOY_BUTTON_A: press_slot(3, me)
				JOY_BUTTON_BACK: shop_toggle = true
		elif event is InputEventJoypadMotion and event.device == pad:
			if event.axis == JOY_AXIS_TRIGGER_LEFT and event.axis_value > 0.5: _melee = true
			elif event.axis == JOY_AXIS_TRIGGER_RIGHT and event.axis_value > 0.5: _aim_reset = true
		return
	if event.is_action_pressed(prefix + "fire"):
		var a = _armed_slot(me)
		if a != null:                     # выбранный каст применяется по кнопке атаки — и выбор снимается:
			_slot = a                     # дальше та же кнопка снова стреляет (пока каст выбран — не стреляем)
			armed = null
		else:
			_fire = true
			_held = true
	elif event.is_action_released(prefix + "fire"):
		_held = false
	elif event.is_action_pressed(prefix + "melee"):
		if _armed_slot(me) != null:
			armed = null                  # выбран каст — ближний бой (правая кнопка) отменяет выбор, удара нет
		else:
			_melee = true
	elif event.is_action_pressed(prefix + "burn"):
		_burn = true
	elif event.is_action_pressed(prefix + "shop"):
		shop_toggle = true
	elif event.is_action_pressed(prefix + "aim_reset"):
		_aim_reset = true
	else:
		for k in 4:
			if event.is_action_pressed(prefix + "item%d" % (k + 1)):
				press_slot(k, me)
		for k in 2:
			if InputMap.has_action(prefix + "potion%d" % (k + 1)) and event.is_action_pressed(prefix + "potion%d" % (k + 1)):
				_slot = 4 + k                 # банка — сразу, без выбора


func press_slot(k: int, me: Dictionary) -> void:
	# Быстрое применение включено — каст срабатывает сразу, к курсору. Выключено — нажатие выбирает (поле рисует
	# дальность и куда упадёт), кнопка атаки или второе нажатие той же ячейки — применяет; после этого выбор
	# снят, атака снова стреляет. ПКМ / F / Esc — отменить выбор. Касты с зарядами — так же (заряд на применение).
	if k >= 4:                                   # ячейки банок: пьётся сразу
		_slot = k
		armed = null
		return
	var items: Array = me.get("items", [])
	var kind = items[k] if k < items.size() else null
	if kind == null:
		armed = null
		return
	var quick := bool(Settings.get_value("game", "quick_items", true))
	var info = items_info.get(str(kind), {})
	var instant: bool = info is Dictionary and info.get("cast", true) == false     # банка — пьётся сразу, без выбора
	if str(kind) == "avatar" and _has_avatar(me):  # аватар уже стоит — второе применение: прыжок к нему, без прицела
		instant = true
	if quick or instant or (armed != null and armed[0] == k):
		_slot = k
		armed = null
		return
	armed = [k, kind]


func _has_avatar(me: Dictionary) -> bool:
	for s in summons:
		if s is Dictionary and s.get("kind") == "avatar" and s.get("owner") == me.get("id"):
			return true
	return false


func cancel_armed() -> bool:
	# Esc: снять выбранный каст (раньше паузы). true — было что снимать.
	if armed == null:
		return false
	armed = null
	return true


func _armed_slot(me: Dictionary):
	if armed == null:
		return null
	var items: Array = me.get("items", [])
	if armed[0] >= items.size() or items[armed[0]] != armed[1]:
		armed = null
		return null
	return armed[0]


func move() -> Array:
	if pad >= 0:
		var ax := Input.get_joy_axis(pad, JOY_AXIS_LEFT_X)
		var ay := Input.get_joy_axis(pad, JOY_AXIS_LEFT_Y)
		return [int(ax > 0.45) - int(ax < -0.45), int(ay > 0.45) - int(ay < -0.45)]
	var dx := int(Input.is_action_pressed(prefix + "right")) - int(Input.is_action_pressed(prefix + "left"))
	var dy := int(Input.is_action_pressed(prefix + "down")) - int(Input.is_action_pressed(prefix + "up"))
	return [dx, dy]


# Атака зажата (луч Света держится, пока true); выбран каст — кнопка атаки его применяет, не стреляет.
func _fire_held(me: Dictionary) -> bool:
	if _armed_slot(me) != null:
		return false
	if pad >= 0:
		return Input.is_joy_button_pressed(pad, JOY_BUTTON_RIGHT_SHOULDER)
	if not (InputMap.has_action(prefix + "fire") and Input.is_action_pressed(prefix + "fire")):
		_held = false                  # отпустили где угодно (хоть над магазином) — луча нет
	return _held


# me — свой маг из снимка (пусто — ещё нет); mouse — курсор в координатах поля.
func command(me: Dictionary, mouse: Vector2, foe = null) -> Dictionary:
	var cmd := {"type": "cmd", "move": move(), "fire": _fire, "melee": _melee, "burn": _burn,
		"hold": _fire_held(me)}
	if _slot != null:
		cmd["slot"] = _slot
	if swap != null:
		cmd["swap"] = swap
		swap = null
	if not me.is_empty():
		var from := Vector2(me["x"], me["y"])
		var mirage = me.get("mirage")              # «Мираж»: колдует копия
		if mirage is Array and mirage.size() == 2:
			from = Vector2(mirage[0], mirage[1])
		var gp: int = pad if pad >= 0 else 0
		var stick := Vector2(Input.get_joy_axis(gp, JOY_AXIS_RIGHT_X), Input.get_joy_axis(gp, JOY_AXIS_RIGHT_Y))
		var stick_dead := 0.95 - 0.05 * float(Settings.get_value("aim", "stick", 6))
		if stick.length() > stick_dead:     # правый стик — прицел, чувствительность из настроек
			cmd["aim"] = stick.angle()
			cmd["reach"] = REACH_FAR
		elif _aim_reset and foe != null:   # R2 — прицел прямо на соперника
			var to := Vector2(foe) - from
			cmd["aim"] = to.angle()
			cmd["reach"] = snappedf(to.length(), 0.1)
		elif move_aim:
			var mv := move()               # клавиатура без мыши: прицел по движению
			if not (mv[0] == 0 and mv[1] == 0):
				_last_move = Vector2(mv[0], mv[1])
			if _last_move != Vector2.ZERO:
				cmd["aim"] = _last_move.angle()
				cmd["reach"] = REACH_FAR
		else:
			var to := mouse - from
			cmd["aim"] = to.angle()
			cmd["reach"] = snappedf(to.length(), 0.1)
			# точка прицела: сервер целится в неё от настоящего места мага (на экране маг отстаёт на буфер) —
			# пуля идёт ровно в центр курсора-прицела
			cmd["aim_at"] = [snappedf(mouse.x, 0.1), snappedf(mouse.y, 0.1)]
	_fire = false
	_melee = false
	_burn = false
	_aim_reset = false
	_slot = null
	return cmd
