# Раннер тестов клиента без сторонних дополнений:
#   godot --headless --path client --script res://tests/run.gd [-- имя_файла_без_.gd ...]
# Находит tests/test_*.gd, зовёт каждый метод test_*, печатает итог; код выхода 1 — что-то упало.
extends SceneTree


var _done := false


# Тесты — в первом кадре, а не в _init: тогда окно уже в дереве и видно (тесты экранов щёлкают мышью).
func _process(_delta: float) -> bool:
	if _done:
		return false
	_done = true
	_run()
	return false


func _run() -> void:
	var only := OS.get_cmdline_user_args()
	var files := []
	for f in DirAccess.get_files_at("res://tests"):
		if f.begins_with("test_") and f.ends_with(".gd") and f != "test_case.gd":
			if only.is_empty() or f.get_basename() in only:
				files.append(f)
	files.sort()
	var passed := 0
	var failed: Array = []
	for f in files:
		var script: GDScript = load("res://tests/" + f)
		if script == null or not script.can_instantiate():     # не собрался (ошибка в нём или в том, что он грузит)
			print("FAIL %s — не загрузился" % f)
			failed.append("%s: файл теста не загрузился (см. ошибки выше)" % f)
			continue
		var t = script.new()
		t.tree = self                      # корень окна — для тестов экранов (щелчки через push_input)
		for m in t.get_method_list():
			var name: String = m["name"]
			if not name.begins_with("test_"):
				continue
			t.current = f.get_basename() + "." + name
			var before: int = t.failures.size()
			var t0 := Time.get_ticks_msec()
			t.call(name)
			var took := Time.get_ticks_msec() - t0
			if t.failures.size() == before:
				passed += 1
				print("ok   %s (%d мс)" % [t.current, took])
			else:
				print("FAIL %s" % t.current)
		failed.append_array(t.failures)
	for msg in failed:
		print("\n" + msg)
	print("\nтестов прошло: %d, ошибок: %d" % [passed, failed.size()])
	quit(1 if failed.size() > 0 else 0)
