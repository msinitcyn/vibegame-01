# Короткие конструкторы элементов интерфейса и тема из шрифтов пакета.
#   UI.theme(assets) — тема (шрифт DejaVu из пакета, тёмные кнопки)
#   UI.label("текст", 18), UI.button("текст", func(): ...), UI.vbox([...]), UI.hbox([...])
extends RefCounted

const BG := Color8(18, 20, 28)
const PANEL := Color8(30, 33, 45)
const ACCENT := Color8(255, 210, 80)
const TEXT := Color8(235, 235, 235)
const DIM := Color8(150, 150, 165)
const TEAM := {"blue": Color(0.51, 0.78, 1.0), "red": Color(1.0, 0.31, 0.31)}


static func theme(assets) -> Theme:
	var t := Theme.new()
	if assets != null:
		var f = assets.font("fonts/DejaVuSansCondensed.ttf")
		if f:
			t.default_font = f
	t.default_font_size = 16
	t.set_color("font_color", "Label", TEXT)
	var normal := _box(Color8(40, 44, 60), Color8(90, 80, 120))
	var hover := _box(Color8(55, 60, 82), ACCENT)
	var pressed := _box(Color8(70, 64, 40), ACCENT)
	var disabled := _box(Color8(30, 32, 40), Color8(60, 60, 70))
	for kind in ["Button"]:
		t.set_stylebox("normal", kind, normal)
		t.set_stylebox("hover", kind, hover)
		t.set_stylebox("pressed", kind, pressed)
		t.set_stylebox("focus", kind, hover)
		t.set_stylebox("disabled", kind, disabled)
		t.set_color("font_color", kind, TEXT)
		t.set_color("font_hover_color", kind, ACCENT)
		t.set_color("font_disabled_color", kind, DIM)
	t.set_stylebox("normal", "LineEdit", _box(Color8(22, 24, 34), Color8(90, 80, 120)))
	t.set_stylebox("focus", "LineEdit", _box(Color8(22, 24, 34), ACCENT))
	t.set_stylebox("panel", "PanelContainer", _box(PANEL, Color8(70, 70, 90)))
	return t


static func _box(bg: Color, border: Color) -> StyleBoxFlat:
	var s := StyleBoxFlat.new()
	s.bg_color = bg
	s.border_color = border
	s.set_border_width_all(1)
	s.set_corner_radius_all(6)
	s.content_margin_left = 10
	s.content_margin_right = 10
	s.content_margin_top = 5
	s.content_margin_bottom = 5
	return s


static func label(text: String, size := 16, color := TEXT) -> Label:
	var l := Label.new()
	l.text = text
	l.add_theme_font_size_override("font_size", size)
	l.add_theme_color_override("font_color", color)
	return l


static func button(text: String, on_press: Callable, size := 16) -> Button:
	var b := Button.new()
	b.text = text
	b.add_theme_font_size_override("font_size", size)
	b.pressed.connect(on_press)
	return b


# «←» назад — на всех экранах одна и та же: левый верхний угол (как в «How to play»: help_screen.gd рисует её сам
# в том же прямоугольнике BACK_RECT). Заголовок экрана — правее неё, с BACK_TITLE_X.
const BACK_RECT := Rect2(16, 11, 56, 38)
const BACK_TITLE_X := 88.0


static func back_button(on_press: Callable) -> Button:
	var b := button("←", on_press, 20)
	b.position = BACK_RECT.position
	b.size = BACK_RECT.size
	b.custom_minimum_size = BACK_RECT.size
	b.focus_mode = Control.FOCUS_NONE
	return b


static func vbox(children: Array, sep := 8) -> VBoxContainer:
	var v := VBoxContainer.new()
	v.add_theme_constant_override("separation", sep)
	for c in children:
		v.add_child(c)
	return v


static func hbox(children: Array, sep := 8) -> HBoxContainer:
	var h := HBoxContainer.new()
	h.add_theme_constant_override("separation", sep)
	for c in children:
		h.add_child(c)
	return h


static func panel(child: Control) -> PanelContainer:
	var p := PanelContainer.new()
	p.add_child(child)
	return p


static func clear(node: Node) -> void:
	for c in node.get_children():
		node.remove_child(c)
		c.queue_free()
