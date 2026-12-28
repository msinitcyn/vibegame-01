# Проверка «Смены земель» на настоящем фоне поля: Мороз (синие) против Земли (красные), эффект landswap у красных
# идёт DURATION секунд; кадр каждые 0.5 с — видно, держится ли смена на картинке фона (field_bg.gd).
#   .venv/bin/python -c "from duel import content_pack; content_pack.build('build/preview_pack')"
#   flatpak run --command=godot org.godotengine.Godot --path client tools/landswap_preview.tscn -- \
#       --pack ../build/preview_pack --out ../build/landswap_preview
extends Node2D

const Assets = preload("res://scripts/content/assets.gd")
const FieldView = preload("res://scripts/render/field_view.gd")


func _arg(name: String, def: String) -> String:
	var args := OS.get_cmdline_user_args()
	var i := args.find(name)
	return args[i + 1] if i >= 0 and i + 1 < args.size() else def


func _mage(id: String, hero: String, x: float, y: float) -> Dictionary:
	return {"id": id, "team": id, "hero": hero, "x": x, "y": y, "r": 14.0, "hp": 80.0, "max_hp": 100.0,
		"mana": 40, "max_mana": 100, "aim": 0.0, "reach": 22, "effects": {}, "shield_hits": 0, "hit_flash": 0.0,
		"melee_flash": 0.0, "shot": 0.0, "burn": null, "dead": null, "moving": false, "mx": 0.0, "my": 0.0}


func _ready() -> void:
	var root := ProjectSettings.globalize_path("res://")
	var pack := root.path_join(_arg("--pack", "../build/preview_pack"))
	var out := root.path_join(_arg("--out", "../build/landswap_preview"))
	DirAccess.make_dir_recursive_absolute(out)
	var content = JSON.parse_string(FileAccess.get_file_as_string(pack.path_join("content.json")))
	if not content is Dictionary:
		print("нет пакета: ", pack)
		get_tree().quit(1)
		return
	var view := FieldView.new()
	view.assets = Assets.new(pack.path_join("files") + "/", content)
	view.me = "blue"
	add_child(view)
	var total := 6.0
	var t := -1.0
	var frame := 0
	var shot_at := -1.0
	while t < total + 1.5:
		var red := _mage("red", "earth", 900.0, 330.0)
		var left := total - t
		if t >= 0.0 and left > 0.0:
			red["effects"] = {"landswap": snappedf(left, 0.01)}
		var st := {"time": 3.0 + t, "mode": "1v1", "field": [1200, 640], "heroes": {"blue": "frost", "red": "earth"},
			"players": [_mage("blue", "frost", 210.0, 300.0), red], "wave": 1, "next_wave": 5.0,
			"mobland": {"blobs": [[780.0, 320.0, 70.0, 3]]}}
		view.state = st
		view.queue_redraw()
		await get_tree().process_frame
		if t - shot_at >= 0.5 - 1e-6:
			shot_at = t
			await RenderingServer.frame_post_draw
			get_viewport().get_texture().get_image().save_png(out.path_join("ls_%02d_%+.1f.png" % [frame, t]))
			frame += 1
		t += 1.0 / 60.0
	get_tree().quit()
