# Проба пакета содержимого: скачать с сервера и проверить ресурсы.
#   godot --headless --path client --script res://tools/pack_probe.gd -- http://127.0.0.1:5561/ <версия>
extends SceneTree

const Pack = preload("res://scripts/content/pack.gd")
const Assets = preload("res://scripts/content/assets.gd")

var pack
var t0 := 0


func _init() -> void:
	var args := OS.get_cmdline_user_args()
	pack = Pack.new()
	root.add_child.call_deferred(pack)
	t0 = Time.get_ticks_msec()
	pack.core_ready.connect(func():
		var a = Assets.new(pack.files_dir(), pack.content)
		print("core ready за %d мс: скачано файлов %d из %d; значок=%s звук=%s шрифт=%s текст=%s артефакт=%s" % [
			Time.get_ticks_msec() - t0, pack.core_total, pack.manifest["files"].size(),
			a.texture("icons/lasso.png") != null, a.sound("sounds/bear.mp3") != null,
			a.font("fonts/DejaVuSansCondensed.ttf") != null, a.text("title"), a.item_name("lasso")]))
	pack.finished.connect(func():
		print("всё за %d мс" % (Time.get_ticks_msec() - t0))
		quit(0))
	pack.failed.connect(func(why): print("ошибка: ", why); quit(1))
	(func(): pack.start(args[0], args[1])).call_deferred()
