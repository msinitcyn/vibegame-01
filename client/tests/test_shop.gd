# Ассортимент магазина (scripts/ui/shop.gd: stock_for) на записанной партии ботов: где маг стоял на магазине
# и покупал — товары есть, купленного среди них нет.
extends "res://tests/test_case.gd"

const Delta = preload("res://scripts/state/delta.gd")
const Shop = preload("res://scripts/ui/shop.gd")


func test_stock_while_in_shop() -> void:
	var state = null
	var seen := 0
	for line in fixture_lines("stream_1v1.jsonl.gz"):
		var row: Dictionary = JSON.parse_string(line)
		if not row.has("msg"):
			continue
		var msg: Dictionary = row["msg"]
		if msg.get("type") == "static":
			state = Delta.apply(state, {"static": msg["static"]})
		elif msg.get("type") == "snap":
			state = Delta.apply(state, msg)
			for p in state.get("players", []):
				var stock := Shop.stock_for(state, p, {})
				if not p.get("in_shop"):
					check(stock.is_empty(), "не на магазине — пусто")
					continue
				seen += 1
				for k in p.get("items", []):
					check(k == null or not (k in stock), "купленное не предлагаем: %s" % k)
	check(seen > 0, "в партии маг ни разу не стоял на магазине")
