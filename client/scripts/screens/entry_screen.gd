# «Как войти?» (первый раз на этом сервере): гостем с именем, войти в аккаунт, создать аккаунт.
# Образец — duel/client_lobby.py (open_entry, play_guest, send_auth). Выбор запоминается для сервера.
extends Control

const UI = preload("res://scripts/ui/ui.gd")
const Settings = preload("res://scripts/settings.gd")

var app
var guest_name: LineEdit
var acc_name: LineEdit
var acc_pass: LineEdit
var error: Label


func setup(a) -> void:
	app = a
	set_anchors_preset(PRESET_FULL_RECT)
	var t = app.assets
	guest_name = LineEdit.new()
	guest_name.max_length = 16
	guest_name.custom_minimum_size = Vector2(300, 0)
	guest_name.text_submitted.connect(func(_x): _guest())
	acc_name = LineEdit.new()
	acc_name.placeholder_text = t.text("acc.name")
	acc_name.max_length = 16
	acc_pass = LineEdit.new()
	acc_pass.placeholder_text = t.text("acc.password")
	acc_pass.secret = true
	acc_pass.text_submitted.connect(func(_x): _auth("login"))
	error = UI.label("", 16, Color8(255, 110, 90))
	var box := UI.vbox([
		UI.label(t.text("entry.title"), 28, UI.ACCENT),
		UI.label(t.text("entry.guest_name"), 16),
		UI.hbox([guest_name, UI.button(t.text("entry.guest"), _guest)]),
		UI.label(t.text("entry.or"), 16, UI.DIM),
		acc_name, acc_pass,
		UI.hbox([UI.button(t.text("entry.login"), func(): _auth("login")),
			UI.button(t.text("entry.register"), func(): _auth("register"))]),
		error], 10)
	for it in app.nav.buttons("entry"):     # кнопки — client/config/navigation.json (в браузере — ни одной)
		box.add_child(UI.button(t.text(it["text"]), it["call"]))
	box.position = Vector2(250, 140)
	add_child(box)
	_fill()


# Подставить прошлое: имя гостя, имя аккаунта и пароль последнего удачного входа (session.gd запоминает).
func _fill() -> void:
	guest_name.text = str(Settings.get_value("player", "name", ""))
	acc_name.text = str(Settings.get_value("player", "account", ""))
	acc_pass.text = str(Settings.get_value("player", "password", ""))


func _notification(what: int) -> void:
	if what == NOTIFICATION_ENTER_TREE and guest_name != null:
		_fill()                               # экран тот же с прошлого раза — значения могли смениться


func _guest() -> void:
	var name := guest_name.text.strip_edges().substr(0, 16)
	if name == "":
		name = app.assets.text("acc.guest_default")
	app.session.enter_as_guest(name)


func _auth(kind: String) -> void:
	error.text = ""
	app.session.pending_login = {"name": acc_name.text.strip_edges(), "password": acc_pass.text}
	app.send({"type": kind, "name": acc_name.text.strip_edges(), "password": acc_pass.text})


func auth_failed(why: String) -> void:
	error.text = app.assets.text("acc.err." + why) if why else "?"
