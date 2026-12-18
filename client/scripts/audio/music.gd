# Музыка меню: одна дорожка по кругу, громкость из настроек. Пока идёт ролик или сценка в справке — молчит
# (у ролика своя музыка, у сценки — только её звуки, как в старом клиенте).
#
#   music.play_menu(assets, files_dir)    # завести (уже играет — ничего)
#   music.hush("demo", true)              # замолчать по причине; hush("demo", false) — снова играть
#   music.hush_while(node)                 # молчать, пока node на экране (в дереве): ролик, сценка
#   music.apply_volume()                  # после смены настроек
extends Node

const PREFERRED := "music/background-normal-01.mp3"
const PREFIX := "music/background-"

var player: AudioStreamPlayer
var _hushed := {}                 # причина -> true: пока есть хоть одна, музыка на паузе


func play_menu(assets, files_dir: String) -> void:
	if player != null:
		_sync()
		return
	if assets == null:
		return
	var path := PREFERRED if FileAccess.file_exists(files_dir + PREFERRED) else _any(files_dir)
	var stream = assets.sound(path) if path != "" else null
	if stream == null:
		return
	if "loop" in stream:
		stream.loop = true
	player = AudioStreamPlayer.new()
	player.stream = stream
	add_child(player)
	apply_volume()
	player.play()
	_sync()


# Любая фоновая дорожка из пакета (папка на диске: при запуске манифеста ещё может не быть).
static func _any(files_dir: String) -> String:
	for f in DirAccess.get_files_at(files_dir + "music"):
		if ("music/" + f).begins_with(PREFIX):
			return "music/" + f
	return ""


func hush(reason: String, on: bool) -> void:
	if on:
		_hushed[reason] = true
	else:
		_hushed.erase(reason)
	_sync()


# Молчать, пока node в дереве: ушёл с экрана любым путём (закрыли, сменился экран, освобождён) — музыка снова
# играет; вернулся — опять молчит. Причина — своя у каждого узла: старая сценка, уходя, не включит музыку новой.
func hush_while(node: Node) -> void:
	var reason := "node%d" % node.get_instance_id()
	node.tree_entered.connect(func(): hush(reason, true))
	node.tree_exited.connect(func(): hush(reason, false))
	if node.is_inside_tree():
		hush(reason, true)


func apply_volume() -> void:
	if player != null:
		player.volume_db = Settings.music_db()


# Выход из игры: остановить и отпустить дорожку (иначе Godot на выходе считает поток MP3 утёкшим).
func stop() -> void:
	if player != null:
		player.stop()
		player.stream = null
		player.queue_free()
		player = null


func _exit_tree() -> void:
	stop()


func _sync() -> void:
	if player == null:
		return
	if not player.playing and _hushed.is_empty():
		player.play()
	player.stream_paused = not _hushed.is_empty()


const Settings = preload("res://scripts/settings.gd")
