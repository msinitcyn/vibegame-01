# Музыка меню молчит, пока на экране ролик или сценка справки, и снова играет, как только они ушли с экрана —
# любым путём. Раньше её включал только «правильный» выход: экран сменился иначе (вызов в партию посреди ролика) —
# музыка молчала до перезапуска игры.
extends "res://tests/test_case.gd"

const Music = preload("res://scripts/audio/music.gd")


func test_hush_follows_node_on_screen() -> void:
	var music = Music.new()
	tree.root.add_child(music)
	var movie := Node.new()
	music.hush_while(movie)
	eq(music._hushed.is_empty(), true, "узел ещё не на экране — музыка играет")
	tree.root.add_child(movie)
	eq(music._hushed.is_empty(), false, "ролик на экране — молчит")
	tree.root.remove_child(movie)               # экран сменился без «правильного» выхода
	eq(music._hushed.is_empty(), true, "ролик ушёл — снова играет")
	tree.root.add_child(movie)
	eq(music._hushed.is_empty(), false, "вернулся — снова молчит")
	movie.free()
	eq(music._hushed.is_empty(), true, "освобождён — играет")
	music.free()


func test_old_demo_does_not_wake_music_of_new_one() -> void:
	var music = Music.new()
	tree.root.add_child(music)
	var old := Node.new()
	music.hush_while(old)
	tree.root.add_child(old)
	var fresh := Node.new()
	music.hush_while(fresh)
	tree.root.add_child(fresh)
	old.free()                                  # старая сценка уходит после того, как встала новая
	eq(music._hushed.is_empty(), false, "новая сценка ещё идёт — молчит")
	fresh.free()
	eq(music._hushed.is_empty(), true)
	music.free()
