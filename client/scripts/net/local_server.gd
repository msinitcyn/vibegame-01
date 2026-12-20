# Серверы на этом компьютере (openspec server-roles): тот же сервер, что в интернете, в другой роли.
#   свой (--role own) — поднимается при запуске игры и живёт до выхода из неё: своя партия, повторы, сценки, пакет
#     содержимого. Слушает только 127.0.0.1, в сети не виден; порты — свободные. Сам выходит, когда клиентов
#     не осталось (игра упала — сервер не висит), см. duel/server: check_private.
#   для сети (--role lan) — «Создать игру для сети»: виден в локальной сети, порты по умолчанию; второй на
#     компьютере не стартует (порт занят — значит, уже работает: просто подключаемся). Гасим при выходе из игры;
#     упала игра — выходит сам без клиентов (--lan-idle).
#
#   var url := LocalServer.start_own()   # "" — запустить нечем; иначе ws://127.0.0.1:<порт>/ (сервер ещё
#                                        #  поднимается — Session.open ждёт его, пока не подключится)
#   var lan := LocalServer.start_lan()   # ws://127.0.0.1:LAN_WS_PORT/ ("" — запустить нечем)
#   LocalServer.stop_all()               # выход из игры
#
# Сборка: рядом с игрой лежит spellgunners-server(.exe). Разработка: python из .venv репозитория
# (python -m duel.server); Godot из flatpak запускает его на самой машине через flatpak-spawn --host.
extends RefCounted

const PORT_FROM := 20000
const PORT_TO := 60000
const LAN_WS_PORT := 5560                # как duel/ws.py: WS_PORT — порт по умолчанию, по нему клиенты в сети

static var pid := -1                     # свой сервер
static var lan_pid := -1                 # сервер для сети, запущенный этой игрой
static var ws_port := 0


static func running() -> bool:
	return pid > 0 and OS.is_process_running(pid)


static func start_own() -> String:
	stop_own()
	var base := _free_ports(3)
	if base < 0:
		return ""
	ws_port = base + 1
	var args := ["--role", "own", "--port", str(base), "--ws-port", str(base + 1), "--content-port", str(base + 2)]
	pid = _spawn(args, "logs/local", true)
	return "ws://127.0.0.1:%d/" % ws_port if pid > 0 else ""


# Сервер для сети: уже работает (наш или запущенный раньше) — второй сам откажется стартовать (порт занят),
# а мы подключимся к работающему.
static func start_lan() -> String:
	if lan_pid <= 0 or not OS.is_process_running(lan_pid):
		lan_pid = _spawn(["--role", "lan"], "logs/lan", false)
		if lan_pid <= 0:
			return ""
	return "ws://127.0.0.1:%d/" % LAN_WS_PORT


static func stop_own() -> void:
	if pid > 0:
		OS.kill(pid)
	pid = -1


static func stop_all() -> void:
	stop_own()
	if lan_pid > 0:
		OS.kill(lan_pid)
	lan_pid = -1


# Запустить сервер с ключами args: собранная игра — spellgunners-server рядом; разработка — python репозитория.
# logs — папка логов в репозитории (разработка); with_lab — партии проверок обучения ИИ в «Повторах».
static func _spawn(args: Array, logs: String, with_lab: bool) -> int:
	var exe_dir := OS.get_executable_path().get_base_dir()
	for name in ["spellgunners-server", "spellgunners-server.exe"]:
		if OS.has_feature("template") and FileAccess.file_exists(exe_dir.path_join(name)):
			if not with_lab:                     # сервер для сети — свои логи и пакет, не вперемешку со своим
				args = args + ["--logs", OS.get_user_data_dir().path_join("lan-server")]
			return OS.create_process(exe_dir.path_join(name), args)
	var root := ProjectSettings.globalize_path("res://").trim_suffix("/").get_base_dir()
	var python := root.path_join(".venv/bin/python")
	var srv := ["-m", "duel.server"] + args + ["--logs", root.path_join(logs)]
	if with_lab:
		srv += ["--lab-replays", root.path_join("ai_runs")]
	if OS.has_environment("FLATPAK_ID"):
		return OS.create_process("flatpak-spawn", ["--host", "--watch-bus", "--directory=" + root,
			"--env=PYTHONPATH=" + root, python] + srv)
	if FileAccess.file_exists(python):
		return OS.create_process("/usr/bin/env", ["PYTHONPATH=" + root, python] + srv)
	return -1


# Начало n свободных портов подряд (проверка: можно ли их занять прямо сейчас); -1 — не нашли.
static func _free_ports(n: int) -> int:
	for attempt in 30:
		var base := randi_range(PORT_FROM, PORT_TO - n)
		var ok := true
		var held := []
		for k in n:
			var probe := TCPServer.new()
			if probe.listen(base + k, "127.0.0.1") != OK:
				ok = false
				break
			held.append(probe)
		for probe in held:
			probe.stop()
		if ok:
			return base
	return -1
