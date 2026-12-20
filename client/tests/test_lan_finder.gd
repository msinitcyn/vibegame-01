extends "res://tests/test_case.gd"

const LanFinder = preload("res://scripts/net/lan_finder.gd")


func test_lan_answer() -> void:
	var g := LanFinder.parse_answer({"type": "here", "game": "duel", "port": 5555, "ws_port": 5560.0,
		"name": "Дом", "players": 3.0}, "10.0.0.7")
	check(g.get("url") == "ws://10.0.0.7:5560/", "адрес — WebSocket того, кто ответил")
	check(g.get("players") == 3, "игроки")
	check(LanFinder.parse_answer({"type": "here", "game": "duel", "port": 5555}, "10.0.0.7").is_empty(),
		"сервер без WebSocket — не в списке")
	check(LanFinder.parse_answer({"type": "here", "game": "other", "ws_port": 1}, "10.0.0.7").is_empty(), "чужая игра")
	check(LanFinder.parse_answer("x", "10.0.0.7").is_empty(), "мусор")
