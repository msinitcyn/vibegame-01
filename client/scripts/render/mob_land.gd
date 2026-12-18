# Земля мобов — пятна вокруг кемпов (снимок: mobland.blobs — [x, y, радиус, клетка]). Формула — та же, что на сервере
# (duel/rules/mobland.py: MobBlob.value, BLOB_REACH, BLOB_WOBBLE): менять обе вместе. Соседние пятна сливаются, как капли.
# Пятна растут и сходят каждую секунду, поэтому в картинку фона их не запекаем: шейдер рисует их поверх фона живьём,
# только когда пятна есть.
#
#   ml.setup(tile, tile_px, rim)     # тайл земли мобов (как тайлы земель, field_bg.gd) и цвет кромки
#   ml.set_blobs(blobs, rect)        # пятна из снимка и прямоугольник, где рисовать (поле с полями окна)
extends Node2D

const MAX_BLOBS := 48

const SHADER := """
shader_type canvas_item;
uniform sampler2D tile_mob : filter_nearest, repeat_enable;
uniform float mob_px = 128.0;
uniform vec4 rim : source_color;
uniform int count = 0;
uniform vec4 blobs[48];               // x, y, радиус, фаза узора края
const float REACH = 1.6;
varying vec2 world;

void vertex() {
	world = VERTEX;
}

float value(vec4 b, vec2 p) {
	vec2 d = p - b.xy;
	float d2 = dot(d, d);
	if (b.z <= 0.0 || d2 >= pow(b.z * 1.2 * REACH, 2.0)) { return 0.0; }
	float a = atan(d.y, d.x);
	float r = b.z * (1.0 + 0.09 * sin(5.0 * a + b.w) + 0.06 * sin(3.0 * a + b.w * 2.3));
	float s = d2 / pow(r * REACH, 2.0);
	return s < 1.0 ? (1.0 - s) * (1.0 - s) : 0.0;
}

void fragment() {
	float edge = pow(1.0 - 1.0 / (REACH * REACH), 2.0);
	float v = 0.0;
	for (int i = 0; i < 48; i++) {
		if (i >= count) { break; }
		v += value(blobs[i], world);
	}
	if (v < edge) { discard; }
	vec3 col = texture(tile_mob, world / mob_px).rgb;
	// светлая кромка у края: границу видно на любой земле
	COLOR = vec4(mix(rim.rgb, col, smoothstep(edge, edge * 1.6, v)), 1.0);
}
"""

var _mat: ShaderMaterial
var _rect := Rect2()
var _seen = null
var _white: ImageTexture


func setup(tile: Texture2D, tile_px: float, rim: Color) -> void:
	var sh := Shader.new()
	sh.code = SHADER
	_mat = ShaderMaterial.new()
	_mat.shader = sh
	_mat.set_shader_parameter("tile_mob", tile)
	_mat.set_shader_parameter("mob_px", tile_px)
	_mat.set_shader_parameter("rim", rim)
	material = _mat
	var img := Image.create_empty(1, 1, false, Image.FORMAT_RGBA8)
	img.fill(Color.WHITE)
	_white = ImageTexture.create_from_image(img)
	visible = false


func set_blobs(blobs: Array, rect: Rect2) -> void:
	if _mat == null or (blobs == _seen and rect == _rect):
		return
	_seen = blobs.duplicate(true)
	_rect = rect
	var arr := PackedVector4Array()
	for b in blobs.slice(0, MAX_BLOBS):
		arr.append(Vector4(float(b[0]), float(b[1]), float(b[2]), float(b[3]) * 1.7))     # фаза — как MobBlob.phase
	var n := arr.size()
	arr.resize(MAX_BLOBS)
	_mat.set_shader_parameter("blobs", arr)
	_mat.set_shader_parameter("count", n)
	visible = n > 0
	queue_redraw()


func _draw() -> void:
	draw_texture_rect(_white, _rect, false)
