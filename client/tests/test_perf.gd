# Замеры кадра и связи (scripts/app/perf.gd): итог секунды, разбор худшего кадра, сводка.
extends "res://tests/test_case.gd"

const Perf = preload("res://scripts/app/perf.gd")


func test_second_summary_and_worst_frame() -> void:
	Perf.reset()
	var t := 1000000
	Perf.begin(t)
	for i in 52:                                # 50 кадров по 18 мс и один в 100 мс с долгим полем
		var slow := i == 20
		Perf.snap_arrived(1.0 + i * 0.033)          # в сводку идут только секунды со снимками
		Perf.add("field", 60000 if slow else 2000)
		Perf.pre_draw(t + (70000 if slow else 5000))
		Perf.post_draw(t + (75000 if slow else 6000))
		t += 100000 if slow else 18000
		Perf.begin(t)
	var s: Dictionary = Perf.last
	check(not s.is_empty(), "секунда закрыта")
	check(absf(s["worst"] - 100.0) < 0.01, "худший кадр")
	eq(s["hitches"], 1, "рывков")
	check(absf(s["worst_of"]["code"] - 70.0) < 0.01 and absf(s["worst_of"]["render"] - 5.0) < 0.01
		and absf(s["worst_of"]["rest"] - 25.0) < 0.01 and absf(s["worst_of"]["field"] - 60.0) < 0.01, "из чего худший кадр")
	check(Perf.for_server().has("worst") and not Perf.for_server().has("ping"), "пинга ещё нет — не шлём")
	Perf.pong(40.0)
	eq(Perf.for_server()["ping"], 40, "пинг")
	check(Perf.report("test").size() > 5, "сводка")
	Perf.reset()


func test_snapshot_gaps() -> void:
	Perf.reset()
	for x in [1.0, 1.1, 1.2, 1.3]:
		Perf.snap_arrived(x)
	check(Perf._jitter() < 0.01, "ровный поток — джиттера нет")
	Perf.snap_arrived(1.7)
	check(Perf._jitter() > 50.0, "провал виден")
	Perf.reset()
