"""Снимки 3D-модели героя под 8 направлений (Blender без окна).

    blender -b --python tools/blender_shots.py -- art/generated/blender/mage-01.glb art/generated/blender/shots 256 20 22.5

Аргументы: модель .glb, папка, размер кадра (пикс), наклон камеры вниз (градусы), шаг направлений (градусы).
Кадры dir_<угол>.png (dir_022.5.png…): угол стрельбы на экране, 0 — вправо, по часовой (90 — вниз к зрителю, 270 — вверх).
Фон прозрачный, свет студийный, у краёв тёмный контур.
"""
import math
import os
import sys

import bpy
from mathutils import Vector

args = sys.argv[sys.argv.index("--") + 1:]
path, out = args[0], args[1]
size = int(args[2]) if len(args) > 2 else 256
tilt = float(args[3]) if len(args) > 3 else 20.0
step = float(args[4]) if len(args) > 4 else 22.5      # шаг направлений, градусы (22.5 — 16 направлений)
os.makedirs(out, exist_ok=True)

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=path)
meshes = [o for o in bpy.data.objects if o.type == "MESH"]
for m in bpy.data.materials:                 # прозрачность материалов (alpha в текстуре) — выключить: фигура цельная
    m.blend_method = "OPAQUE"
    if hasattr(m, "shadow_method"):
        m.shadow_method = "OPAQUE"
    m.use_backface_culling = False
FLAT = os.environ.get("SHOTS_FLAT", "1") == "1"      # плоско, как 2D: цвет детали без света, теней и бликов
if FLAT:
    for m in bpy.data.materials:
        if not m.use_nodes:
            continue
        nt = m.node_tree
        out_node = next((n for n in nt.nodes if n.type == "OUTPUT_MATERIAL"), None)
        bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
        if not (out_node and bsdf):
            continue
        em = nt.nodes.new("ShaderNodeEmission")
        base = bsdf.inputs["Base Color"]
        if base.is_linked:
            nt.links.new(base.links[0].from_socket, em.inputs["Color"])
        else:
            em.inputs["Color"].default_value = base.default_value
        nt.links.new(em.outputs["Emission"], out_node.inputs["Surface"])
ENGINE = os.environ.get("SHOTS_ENGINE", "CYCLES")    # CYCLES — материалы как в Blender; WORKBENCH — быстро, упрощённо
pivot = bpy.data.objects.new("pivot", None)
bpy.context.scene.collection.objects.link(pivot)
for o in bpy.data.objects:
    if o.parent is None and o is not pivot:
        o.parent = pivot

# габариты модели
bpy.context.view_layer.update()
pts = [o.matrix_world @ Vector(c) for o in meshes for c in o.bound_box]
lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
center = (lo + hi) / 2
span = max(hi.x - lo.x, hi.y - lo.y, hi.z - lo.z)

scene = bpy.context.scene
cam_data = bpy.data.cameras.new("cam")
cam_data.type = "ORTHO"
cam_data.ortho_scale = span * 1.35
cam = bpy.data.objects.new("cam", cam_data)
scene.collection.objects.link(cam)
scene.camera = cam
t = math.radians(tilt)
dist = span * 5
cam.location = center + Vector((0, -dist * math.cos(t), dist * math.sin(t)))
cam.rotation_euler = (math.radians(90) - t, 0, 0)

if ENGINE == "CYCLES":
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 24
    scene.cycles.use_denoising = False
    scene.cycles.filter_width = 0.01 if FLAT else 1.5     # плоско — без сглаживания краёв: чистые цвета
    sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN"))
    sun.data.energy = 0.0 if FLAT else 3.0
    sun.rotation_euler = (math.radians(50), 0, math.radians(-35))   # свет сверху-слева
    scene.collection.objects.link(sun)
    world = bpy.data.worlds.new("w"); scene.world = world
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs[1].default_value = 0.0 if FLAT else 0.6
    scene.render.film_transparent = True
scene.render.engine = "BLENDER_WORKBENCH" if ENGINE != "CYCLES" else "CYCLES"
scene.display.shading.light = "STUDIO"
scene.display.shading.color_type = "TEXTURE"
scene.display.shading.show_object_outline = True
scene.display.shading.object_outline_color = (0.02, 0.02, 0.03)
scene.display.shading.show_cavity = True
scene.render.film_transparent = True
scene.render.resolution_x = scene.render.resolution_y = size
scene.render.image_settings.file_format = "PNG"
scene.render.image_settings.color_mode = "RGBA"

# направление стрельбы на экране (0 — вправо, по часовой: 90 — вниз к зрителю, 180 — влево, 270 — вверх)
# -> поворот модели вокруг вертикали (ствол вдоль -Y): 90 - угол
for i in range(round(360 / step)):
    ang = i * step
    pivot.rotation_euler = (0, 0, math.radians(90 - ang))
    scene.render.filepath = os.path.join(out, f"dir_{ang:05.1f}.png")
    bpy.ops.render.render(write_still=True)
print("done", out)
