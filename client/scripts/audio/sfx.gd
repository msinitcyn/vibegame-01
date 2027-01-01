# Звуки партии по событиям снимка (задача 2.5) — как duel/audio.py и duel/game.py (event_sounds, loop_keys).
# Таблицы — из content.json (config: ITEM_SOUNDS, LOOP_SOUNDS, HIT_SOUND, DEATH_SOUND, BUY_SOUND, ROCKET_BLAST_SOUND,
# WAVE_SOUND, SHOOT_VOLUME, SFX_VOLUME),
# правки звуков — sounds/edits.json пакета: start/end — что играть, gain — громче, cuts+every — шаги кусочками.
# Затухание в конце куска (fade_out) — есть; плавное нарастание (fade_in) пока не повторяем.
#
#   sfx.setup(assets)
#   sfx.events(snap["events"])      # на каждый snap
#   sfx.loops(view_state)           # раз в кадр: шаги, чужая земля, ледяная тропа
extends Node

const Units = preload("res://scripts/render/units.gd")
const VOICES := 24

var assets
var level := 5.0                  # громкость звуков 0–10, как в настройках pygame-клиента
var edits := {}
var cfg := {}
var players: Array = []
var ear = null                    # Vector2 — где свой маг (звуки ловушек — только рядом), иначе null
var _fear := {}                   # маг -> сколько длился «Страх» в прошлом кадре (наложен заново — крик)
var looping := {}                 # ключ (кто/звук) -> {player, sound, next}
var _stop_at := {}                # голос -> когда остановить (кусок звука: правка end, шаг из cuts), с
var _fade := {}                   # голос -> [громкость в дБ, сколько секунд затухать до _stop_at] (правка fade_out)


static func now() -> float:
	return Time.get_ticks_msec() / 1000.0


# Кусок звука кончился — голос замолкает (без таймеров: узел могут освободить в любой момент).

func _process(_dt: float) -> void:
	if _stop_at.is_empty():
		return
	var t := now()
	for p in _stop_at.keys():
		if t >= _stop_at[p]:
			p.stop()
			_stop_at.erase(p)
			_fade.erase(p)
		elif _fade.has(p):                     # последние fade_out секунд — громкость к нулю
			var left: float = _stop_at[p] - t
			var f: Array = _fade[p]
			if left < f[1]:
				p.volume_db = f[0] + linear_to_db(maxf(0.0001, left / f[1]))


func _play(p: AudioStreamPlayer, stream: AudioStream, from: float, length := -1.0, fade_out := 0.0) -> void:
	p.stream = stream
	p.play(from)
	_fade.erase(p)
	if length >= 0 and fade_out > 0.0:
		_fade[p] = [p.volume_db, minf(fade_out, length)]
	if length >= 0:
		_stop_at[p] = now() + length
	else:
		_stop_at.erase(p)


func setup(a) -> void:
	assets = a
	cfg = a.content.get("config", {})
	var e = JSON.parse_string(a.bytes("sounds/edits.json").get_string_from_utf8())
	edits = e if e is Dictionary else {}
	for i in VOICES:
		var p := AudioStreamPlayer.new()
		add_child(p)
		players.append(p)


func _volume(base: float, name: String) -> float:
	var gain: float = float(edits.get(name, {}).get("gain", 1.0))
	return minf(1.0, base * float(cfg["SFX_VOLUME"]) * level / 5.0) * gain


func _free_player() -> AudioStreamPlayer:
	for p in players:
		if not p.playing and not looping_uses(p):
			return p
	return null


func looping_uses(p: AudioStreamPlayer) -> bool:
	for k in looping:
		if looping[k]["player"] == p:
			return true
	return false


# Один раз: файл sounds/<file>, громкость base. Правка start/end — по имени файла без .mp3.
func play_file(file: String, base: float) -> void:
	if level <= 0 or assets == null:
		return
	var stream = assets.sound("sounds/" + file)
	var p := _free_player()
	if stream == null or p == null:
		return
	var name := file.get_basename()
	var spec: Dictionary = edits.get(name, {})
	p.volume_db = linear_to_db(maxf(0.0001, _volume(base, name)))
	var start: float = float(spec.get("start", 0.0))
	_play(p, stream, start, float(spec["end"]) - start if spec.has("end") else -1.0, float(spec.get("fade_out", 0.0)))


func events(evs: Array) -> void:
	for ev in evs:
		if not (ev is Array) or ev.is_empty():
			continue
		match ev[0]:
			"shot":
				play_file("shoot02.mp3" if str(ev[1]).begins_with("red") else "shoot01.mp3", cfg["SHOOT_VOLUME"])
			"melee":                            # удар посохом мага (MELEE_SOUND)
				var ms = cfg.get("MELEE_SOUND")
				if ms is Array:
					play_file(ms[0], ms[1])
				else:
					play_file("shoot03.mp3", cfg["SHOOT_VOLUME"])
			"mob_swing":
				play_file("shoot03.mp3", cfg["SHOOT_VOLUME"])
			"ray", "spear", "bounce", "push", "toxin", "pellets":   # выстрел по стилю атаки (STYLE_SOUNDS)
				var ss = cfg["STYLE_SOUNDS"].get(str(ev[0]))
				if ss is Array:
					play_file(ss[0], ss[1])
			"trap_warn", "trap_hit":           # ловушки подземелья — только рядом со своим магом (TRAP_SOUND_R)
				if ear is Vector2 and ev.size() >= 4 \
						and ear.distance_to(Vector2(float(ev[2]), float(ev[3]))) <= float(cfg["TRAP_SOUND_R"]):
					var ts = cfg["TRAP_SOUNDS"].get("warn" if ev[0] == "trap_warn" else str(ev[1]))
					if ts is Array:
						play_file(ts[0], ts[1])
			"chest":                            # сундук открыт (CHEST_SOUND)
				var cs: Array = cfg["CHEST_SOUND"]
				play_file(cs[0], cs[1])
			"boss_dash":                        # рывок босса-Тарана (BOSS_DASH_SOUND)
				var bs: Array = cfg["BOSS_DASH_SOUND"]
				play_file(bs[0], bs[1])
			"hit_mage":
				var h: Array = cfg["HIT_SOUND"]
				play_file(h[0], h[1])
			"dead":
				var d: Array = cfg["DEATH_SOUND"]
				play_file(d[0], d[1])
			"used":
				var s = cfg["ITEM_SOUNDS"].get(ev[2] if ev.size() > 2 else "")
				if s is Array:
					play_file(s[0], s[1])
			"buy":                              # покупка — монетка (BUY_SOUND), не звук самого артефакта
				var b = cfg.get("BUY_SOUND")
				if b is Array:
					play_file(b[0], b[1])
			"rocket_blast":
				var r = cfg.get("ROCKET_BLAST_SOUND")
				if r is Array:
					play_file(r[0], r[1])
			"surge":                            # «Волна»: всплеск на каждую волну
				var w = cfg.get("WAVE_SOUND")
				if w is Array:
					play_file(w[0], w[1])


# Звуки-циклы этого кадра: кто идёт — шаги, кто горит на чужой земле, на ком «Ледяная тропа».
func loops(state) -> void:
	_scream(state)
	var want := {}
	if state != null and state.get("winner") == null and level > 0:
		for p in state.get("players", []):
			var eff: Dictionary = p.get("effects", {})
			if eff.has("invisible") or p.get("hidden"):
				continue
			if p.get("moving") and not eff.has("freeze"):
				want[str(p["id"]) + "/steps"] = "steps"
			if p.get("burn"):
				want[str(p["id"]) + "/enemy-land"] = "enemy-land"
			if eff.has("icewalk"):
				want[str(p["id"]) + "/ice-road"] = "ice-road"
		for c in state.get("clones", []):
			if c.get("moving") and not c.get("effects", {}).has("invisible"):
				want["clone%s/steps" % str(c.get("id"))] = "steps"
	for k in looping.keys():
		if not want.has(k):
			looping[k]["player"].stop()
			_stop_at.erase(looping[k]["player"])
			looping.erase(k)
	var t := now()
	for k in want:
		var kind: String = want[k]
		if not looping.has(k):
			var p := _free_player()
			if p == null:
				continue
			looping[k] = {"player": p, "kind": kind, "next": t, "cut": 0}
		_tick_loop(looping[k], t)


# «Страх»: крик один раз, когда наложен (кадры испуга — units.fear_since, тот же отсчёт).
func _scream(state) -> void:
	var seen := {}
	if state != null and state.get("winner") == null:
		for p in state.get("players", []):
			if not p.get("effects", {}).has("hexed") or p.get("hidden"):
				continue
			var id := str(p["id"])
			var ph := Units.fear_since(p)
			if not _fear.has(id) or ph < float(_fear[id]):
				var s = cfg.get("FEAR_SOUND")
				if s is Array and level > 0:
					play_file(s[0], s[1])
			seen[id] = ph
	_fear = seen


func _tick_loop(l: Dictionary, t: float) -> void:
	if t < l["next"]:
		return
	var kind: String = l["kind"]
	var spec: Dictionary = edits.get(kind, {})
	var info = cfg["LOOP_SOUNDS"].get(kind)
	if not (info is Array):
		return
	var p: AudioStreamPlayer = l["player"]
	var stream = assets.sound("sounds/" + str(info[0]))
	if stream == null:
		return
	p.volume_db = linear_to_db(maxf(0.0001, _volume(info[1], kind)))
	var cuts: Array = spec.get("cuts", [])
	if not cuts.is_empty():                    # шаги: кусочек за кусочком через every секунд
		var cut: Array = cuts[l["cut"] % cuts.size()]
		l["cut"] += 1
		var every: float = float(spec.get("every", 0.3))
		_play(p, stream, float(cut[0]), minf(float(cut[1]), every))
		l["next"] = t + every
		return
	var start: float = float(spec.get("start", 0.0))
	var end = spec.get("end")
	var length: float = (float(end) - start) if end != null else stream.get_length() - start
	_play(p, stream, start)
	l["next"] = t + maxf(0.05, length)         # звук кончился — заводим заново с начала
