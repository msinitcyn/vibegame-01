# Флаги для ручных проверок — все в одном месте. Игровой код спрашивает Dev.get_flag(...), сам командную строку
# не разбирает. Автоматика проверок (щелчки, ходьба, снимок экрана, выход по итогу) — в dev_driver.gd.
#
#   godot --path client -- [флаги]
#
# Куда сразу попасть:
#   --server URL            подключиться к серверу
#   --bot | --mode 1v1|2v2        своя партия на своём сервере (1×1 с ботом, 2×2)
#   --movie ИМЯ             ролик records/movies/ИМЯ.rec.gz        --intro  показать вступительный ролик
#   --replay ИМЯ            сценка артефакта records/demos/ИМЯ.rec.gz во весь экран
#   --help-screen           справка;  --help-tab mages|artifacts|rules, --help-land fire, --help-sel 2,
#                           --help-kind manadrain (земля и строка этого артефакта)
#   --settings | --settings-keys   настройки (главная страница / клавиши)
#   --guest ИМЯ             на сервере — сразу гостем с этим именем
#   --tutorial | --recent | --replay-room ИМЯ    обучение / «Последние игры» / повтор сервера
#   --local-replays         «Replays» из меню: свой сервер, его повторы и партии проверок ИИ
# Выбор героя:
#   --hero ИМЯ              герой при автоматическом выборе;  --no-ready  остаться на выборе героев
#   --pick-preview red:light   показать героя на стороне;  --pick-focus red:flash  открыть его каст
#   --bot-seat              за одним компьютером — выбрать бота в списке красного места
# Автоматика (dev_driver.gd):
#   --shot файл.png СЕКУНД  снимок экрана через СЕКУНД и выход
#   --quit-on-end           выйти, когда партия кончилась (печатает итог)
#   --autofire | --autowalk  щёлкать ЛКМ / держать D через ввод Godot (проверка пути ввода)
#   --debug-input           печатать отправляемые команды движения
#   --clean                 ролик без подсказки «[Esc] skip» и без музыки, звуки полностью (запись в файл; музыку — потом)
#   --fps                   раз в секунду: кадры, худший кадр, сборка снимков, отрисовка поля
extends RefCounted

const VALUED := ["--server", "--mode", "--hero", "--movie", "--replay", "--replay-room", "--guest", "--help-tab",
	"--help-land", "--help-sel", "--help-kind", "--pick-preview", "--pick-focus"]

static var _args: PackedStringArray = []
static var _read := false


static func _all() -> PackedStringArray:
	if not _read:
		_args = OS.get_cmdline_user_args()
		_read = true
	return _args


# Есть ли флаг (--bot, --no-ready…).
static func has(flag: String) -> bool:
	return flag in _all()


# Значение флага с параметром (--movie intro → "intro"); нет — default.
static func value(flag: String, default := "") -> String:
	var a := _all()
	var i := a.find(flag)
	return a[i + 1] if i >= 0 and i + 1 < a.size() else default


# Пара «сторона:имя» (--pick-preview red:light → ["red", "light"]); нет — [].
static func pair(flag: String) -> Array:
	var v := value(flag)
	var parts := v.split(":")
	return [parts[0], parts[1]] if parts.size() == 2 else []


# Режим своей партии: --bot — "1v1", --mode X — X, иначе "".
static func auto_mode() -> String:
	if has("--mode"):
		return value("--mode")
	return "1v1" if has("--bot") else ""


# Запуск сразу куда-то (не в меню): тогда вступительный ролик не показываем.
static func jumps() -> bool:
	for f in _all():
		if f.begins_with("--") and f != "--intro" and f != "--debug-input":
			return true
	return false


# Для тестов: подменить командную строку.
static func use(args: PackedStringArray) -> void:
	_args = args
	_read = true
