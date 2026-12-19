# Приватный сервер одной партии на этом компьютере: «1×1», «2×2», «вдвоём за одним компьютером» из меню.
# Запускается на партию и на ней кончается: игрок ушёл в меню — LocalServer.stop(). Сервер запущен с --private:
# он и сам выходит, когда клиентов не осталось (игра упала — сервер не висит), см. duel/server: check_private.
#
#   var url := LocalServer.start()     # "" — запустить нечем; иначе ws://127.0.0.1:<порт>/ (сервер ещё поднимается —
#                                      #  Session.open ждёт его, пока не подключится)
#   LocalServer.stop()
#
# Сборка: рядом с игрой лежит spellgunners-server(.exe). Разработка: python из .venv репозитория
# (python -m duel.server); Godot из flatpak запускает его на самой машине через flatpak-spawn --host.
# Порты — свободные на этом компьютере (не мешают серверу, запущенному руками), слушает только 127.0.0.1.
extends RefCounted

const PORT_FROM := 20000
const PORT_TO := 60000

static var pid := -1
static var ws_port := 0


static func running() -> bool:
	return pid > 0 and OS.is_process_running(pid)


static func start() -> String:
	stop()
	var base := _free_ports(3)
	if base < 0:
		return ""
	ws_port = base + 1
	var args := ["--host", "127.0.0.1", "--port", str(base), "--ws-port", str(base + 1),
		"--content-port", str(base + 2), "--no-discovery", "--name", "Local", "--private"]
	var exe_dir := OS.get_executable_path().get_base_dir()
	for name in ["spellgunners-server", "spellgunners-server.exe"]:
		if OS.has_feature("template") and FileAccess.file_exists(exe_dir.path_join(name)):
			pid = OS.create_process(exe_dir.path_join(name), args)
			return _url()
	# разработка: репозиторий — папка над client/
	var root := ProjectSettings.globalize_path("res://").trim_suffix("/").get_base_dir()
	var python := root.path_join(".venv/bin/python")
	var srv := ["-m", "duel.server"] + args + ["--logs", root.path_join("logs/local"),
		"--lab-replays", root.path_join("ai_runs")]       # партии проверок обучения ИИ — в «Повторах» меню
	if OS.has_environment("FLATPAK_ID"):
		pid = OS.create_process("flatpak-spawn", ["--host", "--watch-bus", "--directory=" + root,
			"--env=PYTHONPATH=" + root, python] + srv)
	elif FileAccess.file_exists(python):
		pid = OS.create_process("/usr/bin/env", ["PYTHONPATH=" + root, python] + srv)
	return _url()


static func stop() -> void:
	if pid > 0:
		OS.kill(pid)
	pid = -1


static func _url() -> String:
	return "ws://127.0.0.1:%d/" % ws_port if pid > 0 else ""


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
