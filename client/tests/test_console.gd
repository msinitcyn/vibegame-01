# Консоль: ответы не залезают под строку ввода — поле ответов кончается над ней, обрезает и листается.
extends "res://tests/test_case.gd"

const Console = preload("res://scripts/ui/console.gd")


class FakeAssets:
	func text(key: String) -> String:
		return key


class FakeApp:
	var assets = FakeAssets.new()


func test_output_stays_above_input() -> void:
	var c = Console.new()
	tree.root.add_child(c)
	c.setup(FakeApp.new())
	c.size = Vector2(1000, 320)
	c.visible = true
	for i in 60:
		c.add_line("line %d — %s" % [i, "long text ".repeat(30)])
	c._layout()
	var box_bottom: float = c.box.position.y + c.box.size.y
	check(box_bottom <= c.edit.position.y, "ответы кончаются над строкой ввода: %.0f > %.0f" % [box_bottom, c.edit.position.y])
	check(c.box.clip_contents, "лишнее обрезается")
	check(c.box.scroll_active and c.box.scroll_following, "листается, новое — внизу")
	check(c.box.autowrap_mode != TextServer.AUTOWRAP_OFF, "длинные строки переносятся")
	c.free()
