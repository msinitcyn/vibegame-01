# Свой сервер на этом компьютере (задача 6.4): «Играть с ботом», «2 на 2» из меню.
#   var url = LocalServer.start()      # "" — запустить нечем; иначе адрес ws:// (сервер мог ещё не подняться)
#   LocalServer.stop()                  # при выходе из игры
# Сборка: рядом с игрой лежит spellgunners-server(.exe). Разработка: python из .venv репозитория
# (python -m duel.server); Godot из flatpak запускает его на самой машине через flatpak-spawn --host.
# Слушает только 127.0.0.1, порты свои (не мешают серверу, запущенному руками на 5555/5560/5561).
extends RefCounted

const PORT := 5585
const WS_PORT := 5586
const CONTENT_PORT := 5587

static var pid := -1


static func url() -> String:
	return "ws://127.0.0.1:%d/" % WS_PORT


static func start() -> String:
	if pid > 0 and OS.is_process_running(pid):
		return url()
	var args := ["--host", "127.0.0.1", "--port", str(PORT), "--ws-port", str(WS_PORT),
		"--content-port", str(CONTENT_PORT), "--no-discovery", "--name", "Local"]
	var exe_dir := OS.get_executable_path().get_base_dir()
	for name in ["spellgunners-server", "spellgunners-server.exe"]:
		if OS.has_feature("template") and FileAccess.file_exists(exe_dir.path_join(name)):
			pid = OS.create_process(exe_dir.path_join(name), args)
			return url() if pid > 0 else ""
	# разработка: репозиторий — папка над client/
	var root := ProjectSettings.globalize_path("res://").trim_suffix("/").get_base_dir()
	var python := root.path_join(".venv/bin/python")
	var srv := ["-m", "duel.server"] + args + ["--logs", root.path_join("logs/local")]
	if OS.has_environment("FLATPAK_ID"):
		pid = OS.create_process("flatpak-spawn", ["--host", "--watch-bus", "--directory=" + root,
			"--env=PYTHONPATH=" + root, python] + srv)
	elif FileAccess.file_exists(python):
		pid = OS.create_process("/usr/bin/env", ["PYTHONPATH=" + root, python] + srv)
	return url() if pid > 0 else ""


static func stop() -> void:
	if pid > 0:
		OS.kill(pid)
		pid = -1
