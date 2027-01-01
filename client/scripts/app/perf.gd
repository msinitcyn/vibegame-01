# Замеры клиента: из чего складывается кадр и как идёт связь. Собираются всегда (это несколько сложений за кадр),
# показывает их /net в консоли (ui/net_stats.gd), раз в секунду они уходят серверу вместе с пингом.
#
#   Perf.add("field", мкс)          # участок кода занял столько (сложится за кадр)
#   Perf.begin() / pre_draw() / post_draw()   # границы кадра — зовёт ui/net_stats.gd
#   Perf.snap_arrived() / pong(мс) / wire(всего байт) / buffer(запас мс, снимков, голодает ли)
#   Perf.last                       # итог последней секунды (ключи — в _close)
#   Perf.report()                   # сводка за последние KEEP секунд строками (/net report)
#
# Как читать: code — наш код за кадр (сеть, логика, команды рисования), render — отдача кадра видеокарте,
# rest — остальное до следующего кадра (ожидание экрана, видеокарта, браузер). Кадр долгий, а code и render малы —
# не успевает видеокарта или мешает браузер. На компьютере в render входит и ожидание экрана (vsync).
extends RefCounted

const KEEP := 120                     # секунд в сводке
const HITCH := 0.034                  # кадр дольше — рывок (пропущено обновление экрана 60 Гц)
const AWAY := 1000000                  # мкс: «кадр» дольше секунды — вкладка скрыта, окно свёрнуто или загрузка
# Разделы отрисовки поля (field_view.gd _lap): где внутри «field» уходит время.
const FIELD_PARTS := ["f.ground", "f.items", "f.walls", "f.mobs", "f.shots", "f.units", "f.top"]
const PARTS := ["net", "snap", "mix", "field", "hud", "sfx", "fx", "ui"]   # разбор сообщений, сборка снимка,
# сглаживание, поле, полоса, звуки, эффекты по событиям (монеты, цифры урона), виджеты поверх поля
const SLOW_LOAD := 5000               # мкс: первая загрузка дольше — в список медленных (с именем)

static var last := {}
static var history: Array = []        # итоги секунд, старые — первыми
static var away := 0                  # сколько таких пропущено
static var ping := -1.0               # мс, сглаженный; -1 — ещё нет
static var slow_loads: Array = []     # [мс, что] — первые загрузки и сборки дольше SLOW_LOAD (за всё время партий)
static var loads_ms := 0.0            # сколько всего ушло на первые загрузки и сборки
static var loads_n := 0
static var smooth_ms := 0.0           # запас сглаживания (state/buffer.gd delay), мс
static var clock_rate := 1.0          # темп часов картинки к нашим (сервер медленнее — меньше 1)

static var _start := 0                # начало кадра, мкс
static var _pre := 0
static var _post := 0
static var _cur := {}                 # участки текущего кадра, мкс
static var _snaps_in_frame := 0
static var _sec := {}                 # копится за текущую секунду
static var _arrivals: Array = []      # когда пришли последние снимки, с
static var _bytes := -1
static var _ahead := 0.0
static var _buf := 0


static func reset() -> void:
	last = {}
	history = []
	away = 0
	ping = -1.0
	_start = 0
	_pre = 0
	_post = 0
	_cur = {}
	_snaps_in_frame = 0
	_sec = {}
	_arrivals = []
	_bytes = -1
	slow_loads = []
	loads_ms = 0.0
	loads_n = 0


# Первая загрузка или сборка ресурса в партии (значок, звук, лист спрайтов, тайл земли): идёт в «load» кадра (входит
# в тот участок, где случилась — поле, звук… — и отдельно видна в отчёте), медленные — поимённо.
static func loaded(what: String, usec: int) -> void:
	if _arrivals.is_empty() or Time.get_ticks_usec() / 1000000.0 - _arrivals[-1] > 1.0:
		return                                 # не в партии (меню, загрузка — там это и задумано)
	add("load", usec)
	loads_ms += usec / 1000.0
	loads_n += 1
	if usec >= SLOW_LOAD:
		slow_loads.append([usec / 1000.0, what])
		slow_loads.sort_custom(func(a, b): return a[0] > b[0])
		if slow_loads.size() > 8:
			slow_loads.pop_back()


static func add(part: String, usec: int) -> void:
	_cur[part] = int(_cur.get(part, 0)) + usec


# Начался новый кадр: прошлый закончен — учесть его.
static func begin(now_us := -1) -> void:
	var t := now_us if now_us >= 0 else Time.get_ticks_usec()
	if _start > 0 and t - _start < AWAY:
		_count(t - _start)
	elif _start > 0:
		away += 1
	_start = t
	_pre = 0
	_post = 0
	_cur = {}
	_snaps_in_frame = 0


static func pre_draw(now_us := -1) -> void:
	_pre = now_us if now_us >= 0 else Time.get_ticks_usec()


static func post_draw(now_us := -1) -> void:
	_post = now_us if now_us >= 0 else Time.get_ticks_usec()


static func _count(frame_us: int) -> void:
	if _sec.is_empty():
		_sec = {"frames": [], "code": 0.0, "render": 0.0, "parts": {}, "worst": 0.0, "worst_of": {},
			"burst": 0, "snaps": 0, "starved": 0, "gap": 0.0, "bytes": 0, "t": 0.0}
	var ms := frame_us / 1000.0
	var code := maxf(0.0, (_pre - _start) / 1000.0) if _pre > 0 else 0.0
	var render := maxf(0.0, (_post - _pre) / 1000.0) if _post > 0 and _pre > 0 else 0.0
	_sec["frames"].append(ms)
	_sec["t"] += ms / 1000.0
	_sec["code"] += code
	_sec["render"] += render
	for k in _cur:
		_sec["parts"][k] = float(_sec["parts"].get(k, 0.0)) + _cur[k] / 1000.0
	_sec["snaps"] += _snaps_in_frame
	_sec["burst"] = maxi(_sec["burst"], _snaps_in_frame)
	if ms > _sec["worst"]:
		_sec["worst"] = ms
		var of := {"code": code, "render": render, "rest": maxf(0.0, ms - code - render)}
		for k in _cur:
			of[k] = _cur[k] / 1000.0
		_sec["worst_of"] = of
	if _sec["t"] >= 1.0:
		_close()


static func _close() -> void:
	var frames: Array = _sec["frames"]
	var n := float(frames.size())
	var hitches := 0
	for ms in frames:
		if ms > HITCH * 1000.0:
			hitches += 1
	var parts := {}
	for k in PARTS + FIELD_PARTS + ["load"]:
		parts[k] = float(_sec["parts"].get(k, 0.0)) / n
	var t: float = _sec["t"]
	last = {"fps": n / t, "worst": _sec["worst"], "worst_of": _sec["worst_of"], "hitches": hitches,
		"code": _sec["code"] / n, "render": _sec["render"] / n, "parts": parts,
		"ping": ping, "rate": _rate(), "jitter": _jitter(), "gap": _sec["gap"], "burst": _sec["burst"],
		"kbps": _sec["bytes"] / 1024.0 / t, "ahead": _ahead, "buf": _buf, "starved": _sec["starved"] / n,
		"frames": frames,
		"calls": int(Performance.get_monitor(Performance.RENDER_TOTAL_DRAW_CALLS_IN_FRAME)),
		"prims": int(Performance.get_monitor(Performance.RENDER_TOTAL_PRIMITIVES_IN_FRAME)),
		"vram": Performance.get_monitor(Performance.RENDER_VIDEO_MEM_USED) / 1048576.0,
		"nodes": int(Performance.get_monitor(Performance.OBJECT_NODE_COUNT)),
		# утечки: память движка, все объекты и узлы вне дерева — растут от отчёта к отчёту, значит что-то копится
		"mem": Performance.get_monitor(Performance.MEMORY_STATIC) / 1048576.0,
		"objects": int(Performance.get_monitor(Performance.OBJECT_COUNT)),
		"orphans": int(Performance.get_monitor(Performance.OBJECT_ORPHAN_NODE_COUNT))}
	if _sec["snaps"] > 0:                        # в сводку — только секунды партии, без меню и лобби
		history.append(last)
	if history.size() > KEEP:
		history.pop_front()
	_sec = {}


# ------------------------------------------------------------------ связь

static func snap_arrived(now_s := -1.0) -> void:
	var t := now_s if now_s >= 0.0 else Time.get_ticks_usec() / 1000000.0
	if not _arrivals.is_empty() and not _sec.is_empty():
		_sec["gap"] = maxf(_sec["gap"], (t - _arrivals[-1]) * 1000.0)
	_arrivals.append(t)
	if _arrivals.size() > 61:
		_arrivals.pop_front()
	_snaps_in_frame += 1


static func pong(ms: float) -> void:
	ping = ms if ping < 0.0 else lerpf(ping, ms, 0.3)


static func wire(total: int) -> void:
	if _bytes >= 0 and total >= _bytes and not _sec.is_empty():
		_sec["bytes"] += total - _bytes
	_bytes = total


# Запас картинки: на сколько мс показ отстаёт от последнего снимка; starved — снимки кончились, картинка стоит.
static func buffer(ahead_ms: float, snaps: int, starved: bool) -> void:
	_ahead = ahead_ms
	_buf = snaps
	if starved and not _sec.is_empty():
		_sec["starved"] += 1


static func _rate() -> float:
	if _arrivals.size() < 2 or Time.get_ticks_usec() / 1000000.0 - _arrivals[-1] > 2.0:
		return 0.0
	return (_arrivals.size() - 1) / maxf(0.001, _arrivals[-1] - _arrivals[0])


# Разброс промежутков между снимками, мс (среднее отклонение от среднего — как в старом клиенте).
static func _jitter() -> float:
	if _arrivals.size() < 3:
		return 0.0
	var mean: float = (_arrivals[-1] - _arrivals[0]) / (_arrivals.size() - 1)
	var sum := 0.0
	for i in range(1, _arrivals.size()):
		sum += absf(_arrivals[i] - _arrivals[i - 1] - mean)
	return sum / (_arrivals.size() - 1) * 1000.0


# Числа для сервера (duel/server/room.py: STAT_KEYS) — их видит и соперник в /net, и лог сервера.
static func for_server() -> Dictionary:
	if last.is_empty():
		return {}
	var out := {"rate": snappedf(last["rate"], 0.1), "jitter": snappedf(last["jitter"], 0.1), "buf": last["buf"],
		"fps": roundi(last["fps"]), "worst": snappedf(last["worst"], 0.1), "code": snappedf(last["code"], 0.1),
		"render": snappedf(last["render"], 0.1), "web": 1 if OS.has_feature("web") else 0}
	if ping >= 0.0:
		out["ping"] = roundi(ping)
	return out


# ------------------------------------------------------------------ сводка

static func _avg(key: String) -> float:
	var sum := 0.0
	for h in history:
		sum += float(h[key])
	return sum / maxi(1, history.size())


static func _max(key: String) -> float:
	var out := 0.0
	for h in history:
		out = maxf(out, float(h[key]))
	return out


# Строка разделов поля: «ground 0.4, items 0.2, …».
static func field_split(of: Dictionary) -> String:
	var inner := PackedStringArray()
	for k in FIELD_PARTS:
		inner.append("%s %.1f" % [k.substr(2), float(of.get(k, 0.0))])
	return ", ".join(inner)


static func split(of: Dictionary) -> String:
	var parts := PackedStringArray()
	for k in ["code", "render", "rest"]:
		parts.append("%s %.1f" % [k, float(of.get(k, 0.0))])
	var inner := PackedStringArray()
	var known := 0.0
	for k in PARTS:
		known += float(of.get(k, 0.0))
		inner.append("%s %.1f" % [k, float(of.get(k, 0.0))])
	inner.append("other %.1f" % maxf(0.0, float(of.get("code", 0.0)) - known))
	return "%s  (in code: %s; first-time loads among them %.1f)" % [", ".join(parts), ", ".join(inner), float(of.get("load", 0.0))]


static func report(version := "") -> PackedStringArray:
	var out := PackedStringArray()
	if history.is_empty():
		out.append("no data yet: play a match first")
		return out
	var frames := []
	var hitches := 0
	var worst: Dictionary = history[0]
	var mean := {"code": _avg("code"), "render": _avg("render")}
	for h in history:
		frames.append_array(h["frames"])
		hitches += int(h["hitches"])
		if h["worst"] > worst["worst"]:
			worst = h
		for k in PARTS + FIELD_PARTS + ["load"]:   # и части поля (f.*) — иначе в средних нули
			mean[k] = float(mean.get(k, 0.0)) + float(h["parts"].get(k, 0.0)) / history.size()
	frames.sort()
	var total := 0.0
	for ms in frames:
		total += ms
	var avg: float = total / frames.size()
	mean["rest"] = maxf(0.0, avg - mean["code"] - mean["render"])
	out.append("Spellgunners %s, last %d s of play, frames over 1 s skipped: %d" % [version, history.size(), away])
	out.append("system: " + system())
	out.append("frames: %.0f FPS, average %.1f ms, 95%% under %.1f ms, 99%% under %.1f ms, worst %.1f ms, hitches over 34 ms: %d" % [
		1000.0 / avg, avg, frames[int((frames.size() - 1) * 0.95)], frames[int((frames.size() - 1) * 0.99)],
		frames[-1], hitches])
	out.append("average frame, ms: " + split(mean))
	out.append("worst frame, ms: " + split(worst["worst_of"]))
	out.append("field, ms: average " + field_split(mean) + "  |  worst frame " + field_split(worst["worst_of"]))
	var slow := PackedStringArray()
	for s in slow_loads:
		slow.append("%s %.0f" % [s[1], s[0]])
	out.append("first-time loads during play: %d, %.0f ms in all; slowest, ms: %s" % [loads_n, loads_ms, ", ".join(slow) if not slow.is_empty() else "none over 5 ms"])
	out.append("network: ping %.0f ms, %.1f snapshots/s, jitter %.1f ms, longest gap %.0f ms, up to %d snapshots in one frame, %.1f KB/s" % [
		maxf(0.0, ping), _avg("rate"), _avg("jitter"), _max("gap"), int(_max("burst")), _avg("kbps")])
	out.append("smoothing: buffer %.0f ms, picture %.0f ms behind, no fresh snapshot in %.1f%% of frames, game clock rate %.3f" % [
		smooth_ms, _avg("ahead"), _avg("starved") * 100.0, clock_rate])
	out.append("scene: %.0f draw calls (max %.0f), %.0f primitives, %.0f MB video memory, %.0f nodes" % [
		_avg("calls"), _max("calls"), _avg("prims"), _max("vram"), _avg("nodes")])
	out.append("memory: %.0f MB, %.0f objects, %.0f orphan nodes (at the end of the window; growing between reports = leak)" % [
		float(history[-1].get("mem", 0.0)), float(history[-1].get("objects", 0)), float(history[-1].get("orphans", 0))])
	return out


static var _system := ""


# Где запущено: видеокарта, окно, браузер. В браузере движок видит только «WebKit WebGL» — настоящее имя
# видеокарты спрашиваем у браузера: «SwiftShader» или «llvmpipe» в нём значит, что рисует процессор.
static func system() -> String:
	if _system == "":
		var gpu := RenderingServer.get_video_adapter_name()
		if OS.has_feature("web"):
			var got = JavaScriptBridge.eval("""(function () {
				try {
					var gl = document.createElement('canvas').getContext('webgl');
					var e = gl.getExtension('WEBGL_debug_renderer_info');
					var name = gl.getParameter(e ? e.UNMASKED_RENDERER_WEBGL : gl.RENDERER);
					var lose = gl.getExtension('WEBGL_lose_context');
					if (lose) lose.loseContext();
					return name + ' | ' + navigator.userAgent;
				} catch (err) { return 'unknown GPU | ' + navigator.userAgent; }
			})()""", true)
			if got != null:
				gpu = str(got)
		_system = "%s, %s" % [OS.get_name(), gpu]
	var w := DisplayServer.window_get_size()
	return "%s, window %dx%d, screen %.0f Hz" % [_system, w.x, w.y, maxf(0.0, DisplayServer.screen_get_refresh_rate())]
