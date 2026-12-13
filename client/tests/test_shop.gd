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


# Панель строится (refresh) — и с купленным, и с пустыми слотами: раньше «(items or [])» падало
# (в GDScript or даёт bool) и панели с товарами не было — купить было нельзя.
class FakeAssets:
	var content := {"items": {}, "config": {}}
	func texture(_p): return null
	func font(_p): return null
	func item_name(k): return k
	func item_help(_k): return ""


func test_panel_builds() -> void:
	var shop = Shop.new()
	var bought := []
	shop.setup(FakeAssets.new(), func(k): bought.append(k))
	var state := {"shops": [{"kind": "arena", "stock": ["boots", "armor"]}], "players": []}
	var me := {"id": "blue", "team": "blue", "in_shop": true, "shop": "arena", "level": 1,
		"items": [null, "gun", null, null]}
	shop.refresh(state, me, "play")
	eq(shop.stock, ["boots", "armor"], "две покупки")
	check(shop.visible, "панель видна")
	eq(shop.position, Vector2(0, 84), "синему — у левого верхнего угла поля")
	shop.refresh(state, me.merged({"in_shop": false}, true), "play")
	check(not shop.visible, "сошёл с магазина — панели нет")
	shop.free()
