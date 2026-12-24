# Сценка «Волны» на настоящем фоне поля: река из трещин земли (field_bg.gd + sprites/river_<земля>.png), рябь,
# льдины и валы (wave_fx.gd). Пакет — собранный из репозитория:
#   .venv/bin/python -c "from duel import content_pack; content_pack.build('build/preview_pack')"
#   flatpak run --command=godot org.godotengine.Godot --path client tools/river_preview.tscn -- \
#       --pack ../build/preview_pack --out ../build/river_preview
# Снимки: <out>/river_<синие>_<красные>.png — по паре героев (у каждой своя пара земель).
extends Node2D

const Assets = preload("res://scripts/content/assets.gd")
const FieldView = preload("res://scripts/render/field_view.gd")
const PAIRS := [["frost", "fire"], ["earth", "dark"], ["wind", "light"]]


func _arg(name: String, def: String) -> String:
	var args := OS.get_cmdline_user_args()
	var i := args.find(name)
	return args[i + 1] if i >= 0 and i + 1 < args.size() else def


func _ready() -> void:
	var root := ProjectSettings.globalize_path("res://")
	var pack := root.path_join(_arg("--pack", "../build/preview_pack"))
	var out := root.path_join(_arg("--out", "../build/river_preview"))
	DirAccess.make_dir_recursive_absolute(out)
	var content = JSON.parse_string(FileAccess.get_file_as_string(pack.path_join("content.json")))
	if not content is Dictionary:
		print("нет пакета: ", pack)
		get_tree().quit(1)
		return
	var view := FieldView.new()
	view.assets = Assets.new(pack.path_join("files") + "/", content)
	view.me = null
	add_child(view)
	if "--thorns" in OS.get_cmdline_user_args():    # терновник: растёт, стоит, уходит в землю (кадры 1/15 с)
		var n := 0
		for life in [8.0, 7.9, 7.8, 7.7, 7.6, 7.5, 7.4, 7.3, 7.2, 7.0, 6.5, 6.0, 5.5, 5.0, 4.5, 4.0,
				0.6, 0.5, 0.4, 0.3, 0.2, 0.1, 0.02]:
			var st := _state("earth", "dark", 8.0 - life)
			st["lanes"] = []
			st["surges"] = []
			st["obstacles"] = [{"kind": "trees", "id": 3, "x": 260.0, "y": 360.0, "angle": 0.35, "len": 600.0,
				"start": 0.0, "life": life}]
			var foe := _mage("red", "dark", 448.0, 428.0)            # враг лезет сквозь стену
			foe["moving"] = true
			var own := _mage("blue", "earth", 654.0, 503.0)          # свой проходит
			own["moving"] = true
			st["players"] = [own, foe]
			view.state = st
			view.queue_redraw()
			for i in (16 if n == 0 else 2):
				await get_tree().process_frame
			await RenderingServer.frame_post_draw
			get_viewport().get_texture().get_image().save_png(out.path_join("thorns_%03d.png" % n))
			n += 1
		get_tree().quit()
		return
	if "--film" in OS.get_cmdline_user_args():      # кадры для гифки: волны катятся, 1/15 с
		var n := 0
		var t := 0.0
		while t < 3.2:
			view.state = _state("frost", "fire", t)
			view.queue_redraw()
			for i in (16 if n == 0 else 2):
				await get_tree().process_frame
			await RenderingServer.frame_post_draw
			get_viewport().get_texture().get_image().save_png(out.path_join("film_%03d.png" % n))
			n += 1
			t += 1.0 / 15.0
		get_tree().quit()
		return
	for pair in PAIRS:
		view.state = _state(pair[0], pair[1])
		view.queue_redraw()
		for i in 16:                          # фон печётся несколько кадров; поле — как в игре, каждый кадр
			view.queue_redraw()
			await get_tree().process_frame
		await RenderingServer.frame_post_draw
		get_viewport().get_texture().get_image().save_png(out.path_join("river_%s_%s.png" % pair))
	get_tree().quit()


func _mage(id: String, hero: String, x: float, y: float) -> Dictionary:
	return {"id": id, "team": id, "hero": hero, "x": x, "y": y, "r": 14.0, "hp": 80.0, "max_hp": 100.0,
		"mana": 40, "max_mana": 100, "aim": 0.0, "reach": 22, "effects": {}, "shield_hits": 0, "hit_flash": 0.0,
		"melee_flash": 0.0, "shot": 0.0, "burn": null, "dead": null, "moving": false, "mx": 0.0, "my": 0.0}


func _state(blue: String, red: String, t := -1.0) -> Dictionary:
	# две полосы: длинная слева направо через нейтральную полосу в землю красных и косая у синих
	var lanes := [
		{"id": 1, "owner": "blue", "x": 230.0, "y": 300.0, "ang": 0.0, "len": 800.0, "w": 200.0,
			"left": 3.0, "total": 5.0, "full": 800.0},
		{"id": 2, "owner": "blue", "x": 80.0, "y": 690.0, "ang": -0.6, "len": 560.0, "w": 200.0,
			"left": 3.0, "total": 5.0, "full": 800.0},
	]
	var surges := [{"id": 1, "x": 640.0, "y": 300.0, "ang": 0.0}, {"id": 2, "x": 330.0, "y": 517.0, "ang": -0.6}]
	var now := 3.0
	if t >= 0.0:                                  # плёнка: волны едут по полосам со скоростью WAVE_SPEED
		now = 3.0 + t
		var d := 60.0 + 170.0 * t
		surges = [{"id": 1, "x": 230.0 + d, "y": 300.0, "ang": 0.0},
			{"id": 2, "x": 80.0 + d * cos(-0.6), "y": 690.0 + d * sin(-0.6), "ang": -0.6}]
	return {"time": now, "mode": "1v1", "field": [1200, 640], "heroes": {"blue": blue, "red": red},
		"players": [_mage("blue", blue, 210.0, 300.0), _mage("red", red, 900.0, 330.0)],
		"lanes": lanes, "surges": surges, "wave": 1, "next_wave": 5.0,
		"mobland": {"blobs": [[780.0, 320.0, 70.0, 3]]}}             # земля мобов под полосой
