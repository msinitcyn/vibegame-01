# Основа тестов клиента: методы test_* наследника зовёт tests/run.gd; проверки копят ошибки.
extends RefCounted

var failures: Array = []
var tree: SceneTree                   # раннер (tests/run.gd): tree.root — окно для тестов экранов
var current := ""


func check(cond: bool, what: String = "") -> bool:
	if not cond:
		failures.append("%s: %s" % [current, what if what else "проверка не прошла"])
	return cond


func eq(got, want, what: String = "") -> bool:
	if got == want:
		return true
	var g := str(got)
	var w := str(want)
	failures.append("%s: %s\n    было:  %s\n    нужно: %s" % [current, what if what else "не равно",
		g.substr(0, 400), w.substr(0, 400)])
	return false


# Файл из папки tests/fixtures (gz — распаковать).
func fixture_lines(name: String) -> PackedStringArray:
	var bytes := FileAccess.get_file_as_bytes("res://tests/fixtures/" + name)
	if name.ends_with(".gz"):
		bytes = bytes.decompress_dynamic(-1, FileAccess.COMPRESSION_GZIP)
	return bytes.get_string_from_utf8().split("\n", false)
