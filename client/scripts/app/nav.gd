# Навигация: какой экран показать. Правила — в client/config/navigation.json; здесь — только их исполнение.
#   go_home(note)  — домашний экран нынешнего состояния (меню / лобби / комната), стопка «поверх» забывается;
#   show_flow(sc)  — экран, который показывает связь (вход, комната, поле): он же дом в состоянии room;
#   open_over(sc)  — экран поверх нынешнего; back() — закрыть: туда, откуда открыт, если туда сейчас можно;
#   buttons(name)  — кнопки экрана из правил; key_action(name, key) — действие клавиши.
extends RefCounted

const CONFIG := "res://config/navigation.json"

var app
var rules := {}
var plat := ""                        # раздел платформы (platforms.<desktop|web>); тесты подменяют
var flow: Control = null              # последний экран связи (комната или поле)
var _from: Array = []                 # стопка: откуда открыт каждый экран поверх


func setup(a, config := {}, platform_name := "") -> void:
	app = a
	rules = config if not config.is_empty() else load_rules()
	plat = platform_name if platform_name != "" else platform()


# Раздел своей платформы: home, start, buttons, keys.
func _own() -> Dictionary:
	return rules.get("platforms", {}).get(plat, {})


static func load_rules() -> Dictionary:
	var parsed = JSON.parse_string(FileAccess.get_file_as_string(CONFIG))
	return parsed if parsed is Dictionary else {}


static func platform() -> String:
	return "web" if OS.has_feature("web") else "desktop"


# ------------------------------------------------------------------ состояние

func state() -> String:
	var s = app.session
	if s == null:
		return "offline"
	if s.entered and not s.away:
		return "room"
	if s == app.remote:
		if s.joined:
			return "server"
		if s.is_open():
			return "joining"
	return "offline"


func screen(name: String):
	return flow if name == "flow" else app.get(name + "_screen")


# Экран можно показать сейчас: свой (из screens) — только в своём состоянии; поверх — всегда.
func allowed(sc) -> bool:
	if sc == null or not is_instance_valid(sc):
		return false
	var screens: Dictionary = rules.get("screens", {})
	for name in screens:
		if screen(name) == sc:
			return state() in screens[name]
	return true


# ------------------------------------------------------------------ переходы

func home():
	return screen(str(_own().get("home", {}).get(state(), "menu")))


func go_home(note := "") -> void:
	_from.clear()
	var sc = home()
	if sc == null:
		sc = app.menu_screen
	if sc.has_method("build_home"):
		sc.build_home()
	app.show_screen(sc)
	if note != "" and sc.has_method("show_note"):
		sc.show_note(note)


func show_flow(sc: Control) -> void:
	flow = sc
	_from.clear()
	app.show_screen(sc)


func open_over(sc: Control) -> void:
	var here = app.current_screen()
	var at := _from.find(sc)
	if at >= 0:                           # уже открыт ниже в стопке — вернуться к нему, а не открывать петлю
		_from.resize(at)
	elif here != null and here != sc:
		_from.push_back(here)
	app.show_screen(sc)


func back() -> void:
	while not _from.is_empty():
		var sc = _from.pop_back()
		if allowed(sc):
			if sc.has_method("build_home"):
				sc.build_home()
			app.show_screen(sc)
			return
	go_home()


# ------------------------------------------------------------------ кнопки и клавиши

# Кнопки экрана на этой платформе: [{action, text, connects, call}]. Действие — из own (действия самого экрана)
# или app.actions(); сейчас недоступно (Callable() — feedback без адреса) — кнопки нет.
func buttons(name: String, own := {}) -> Array:
	var out := []
	var acts: Dictionary = app.actions()
	for b in _own().get("buttons", {}).get(name, []):
		var id := str(b["action"])
		var call = own.get(id, acts.get(id))
		if not (call is Callable) or not call.is_valid():
			continue
		out.append({"action": id, "text": str(b.get("text", id)), "connects": bool(b.get("connects", false)),
			"call": call})
	return out


func key_action(name: String, keycode: int) -> String:
	return str(_own().get("keys", {}).get(name, {}).get(OS.get_keycode_string(keycode), ""))


func start_action() -> String:
	return str(_own().get("start", ""))
