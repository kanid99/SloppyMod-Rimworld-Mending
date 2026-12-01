"""Shared Blender pipeline for the 3D-modelled building sprites.

Run the building scripts with a Python that has the `bpy` module (pip install bpy==4.2.0,
Python 3.11) - no Blender install or display is needed:

    python3 Source/Art/model3d/build_all.py

Conventions
-----------
* One Blender unit is one RimWorld cell. +X is east, +Y is north, +Z is up.
* RimWorld draws buildings in a mild oblique view: tops keep their footprint size and the
  south-facing sides show below them. That is done here as a SHEAR, not a tilted camera:
  every vertex moves north by K * height and the camera looks straight down. A tilted camera
  would squash the top faces, so a 3x1 bench would no longer fill its 3x1 footprint.
* `ref_height` is the height that lands exactly on the footprint (a bench's worktop, the
  repair centre's port rails). Anything taller leans north of it, anything lower south.
* Colours that the C# or a checker samples (port rails, chevrons) are EMISSION materials, so
  the light does not shift them: what is written here is what is in the PNG.
* The outer silhouette gets a dark outline in post, the way RimWorld's sprites have one.
"""
import math
import os

import bpy
import bmesh
import numpy as np
from mathutils import Vector

K = 0.25            # northward lean per unit of height (the oblique)
OUTLINE = (24, 24, 24)

# 'lit': physically lit Cycles render (the benches). 'flat': VFE Factory's look - every face one
# tone from a fixed light direction, chamfered (not rounded) blocks, contact darkening from
# ambient occlusion instead of cast shadows, no noise. Set by render_building(style=...).
STYLE = 'lit'
FLAT_LIGHT = (0.0, 0.10, 1.0)       # towards the light: overhead, as VFE shade (tops lightest,
                                    # bevels ~0.8, fronts ~0.5 - left and right bevels alike)
FLAT_AMBIENT = 0.36                 # tone of a face turned away from it
FLAT_DIFFUSE = 0.64                 # top faces come out at ~1.0 of the base colour
# 'cel': the flat style with hard tone bands (N.L threshold -> tone) and drawn lines.
CEL_LIGHT = (-0.30, 0.30, 0.90)
CEL_BANDS = [(0.0, 0.50), (0.25, 0.64), (0.62, 0.82), (0.88, 1.0)]
CEL_LINE = (62, 62, 64)
CEL_MIX = 0.5        # 0 = smooth flat shading, 1 = hard cel bands
CEL_LINE_W = 0.7     # line width in final pixels

FLAT_AO = 0.15                      # how much contact darkening
FLAT_AO_DIST = 0.30                 # over how far (cells)


# ----------------------------------------------------------------- scene

def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.engine = 'CYCLES'
    scene.cycles.device = 'CPU'
    scene.cycles.samples = 48
    scene.cycles.use_denoising = True
    scene.cycles.max_bounces = 4
    scene.render.film_transparent = True
    scene.view_settings.view_transform = 'Standard'
    scene.view_settings.look = 'None'
    scene.render.image_settings.file_format = 'PNG'
    scene.render.image_settings.color_mode = 'RGBA'

    world = bpy.data.worlds.new('World')
    scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes['Background']
    bg.inputs['Color'].default_value = (0.62, 0.64, 0.68, 1)
    bg.inputs['Strength'].default_value = 0.55

    # Key light from the upper left, as RimWorld's own sprites are shaded.
    sun = bpy.data.lights.new('Sun', 'SUN')
    sun.energy = 3.2
    sun.angle = math.radians(12)
    obj = bpy.data.objects.new('Sun', sun)
    scene.collection.objects.link(obj)
    obj.rotation_euler = (math.radians(-40), math.radians(-28), 0)
    return scene


# ----------------------------------------------------------------- materials

_mats = {}


def mat(name, color, rough=0.55, metal=0.0, emit=False):
    """A material; `color` is 0-255 sRGB. Cached by name."""
    if name in _mats:
        return _mats[name]
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new('ShaderNodeOutputMaterial')
    lin = tuple(srgb_to_lin(c / 255.0) for c in color) + (1.0,)
    if emit:
        sh = nt.nodes.new('ShaderNodeEmission')
        sh.inputs['Color'].default_value = lin
        sh.inputs['Strength'].default_value = 1.0
        nt.links.new(sh.outputs[0], out.inputs['Surface'])
    elif STYLE in ('flat', 'cel'):
        _flat_nodes(nt, out, lin)
    else:
        sh = nt.nodes.new('ShaderNodeBsdfPrincipled')
        sh.inputs['Base Color'].default_value = lin
        sh.inputs['Roughness'].default_value = rough
        sh.inputs['Metallic'].default_value = metal
        nt.links.new(sh.outputs[0], out.inputs['Surface'])
    m['stuff'] = 0
    _mats[name] = m
    return m


def _flat_nodes(nt, out, lin):
    """Emission = colour x (ambient + diffuse x max(0, N.L)) x AO mix: one tone per face."""
    geo = nt.nodes.new('ShaderNodeNewGeometry')
    dot = nt.nodes.new('ShaderNodeVectorMath')
    dot.operation = 'DOT_PRODUCT'
    L = Vector(CEL_LIGHT if STYLE == 'cel' else FLAT_LIGHT).normalized()
    dot.inputs[1].default_value = (L.x, L.y, L.z)
    nt.links.new(geo.outputs['Normal'], dot.inputs[0])
    clamp = nt.nodes.new('ShaderNodeMath')
    clamp.operation = 'MAXIMUM'
    clamp.inputs[1].default_value = 0.0
    nt.links.new(dot.outputs['Value'], clamp.inputs[0])
    if STYLE == 'cel':
        # a few hard tone bands instead of a continuous falloff
        ramp = nt.nodes.new('ShaderNodeValToRGB')
        ramp.color_ramp.interpolation = 'CONSTANT'
        els = ramp.color_ramp.elements
        els[0].position = 0.0
        els[0].color = (CEL_BANDS[0][1],) * 3 + (1,)
        els[1].position = CEL_BANDS[1][0]
        els[1].color = (CEL_BANDS[1][1],) * 3 + (1,)
        for pos, val in CEL_BANDS[2:]:
            e = els.new(pos)
            e.color = (val,) * 3 + (1,)
        nt.links.new(clamp.outputs[0], ramp.inputs['Fac'])
        band = nt.nodes.new('ShaderNodeSeparateColor')
        nt.links.new(ramp.outputs['Color'], band.inputs[0])
        smooth = nt.nodes.new('ShaderNodeMath')
        smooth.operation = 'MULTIPLY_ADD'
        smooth.inputs[1].default_value = FLAT_DIFFUSE
        smooth.inputs[2].default_value = FLAT_AMBIENT
        nt.links.new(clamp.outputs[0], smooth.inputs[0])
        # part-way between the hard bands and the continuous falloff
        lit = nt.nodes.new('ShaderNodeMix')
        lit.data_type = 'FLOAT'
        lit.inputs['Factor'].default_value = CEL_MIX
        nt.links.new(smooth.outputs[0], lit.inputs['A'])
        nt.links.new(band.outputs[0], lit.inputs['B'])
    else:
        lit = nt.nodes.new('ShaderNodeMath')
        lit.operation = 'MULTIPLY_ADD'
        lit.inputs[1].default_value = FLAT_DIFFUSE
        lit.inputs[2].default_value = FLAT_AMBIENT
        nt.links.new(clamp.outputs[0], lit.inputs[0])
    ao = nt.nodes.new('ShaderNodeAmbientOcclusion')
    ao.inputs['Distance'].default_value = FLAT_AO_DIST
    ao.samples = 16
    aomix = nt.nodes.new('ShaderNodeMath')
    aomix.operation = 'MULTIPLY_ADD'
    aomix.inputs[1].default_value = FLAT_AO
    aomix.inputs[2].default_value = 1.0 - FLAT_AO
    nt.links.new(ao.outputs['AO'], aomix.inputs[0])
    tone = nt.nodes.new('ShaderNodeMath')
    tone.operation = 'MULTIPLY'
    nt.links.new(lit.outputs[0], tone.inputs[0])
    nt.links.new(aomix.outputs[0], tone.inputs[1])
    col = nt.nodes.new('ShaderNodeMix')
    col.data_type = 'RGBA'
    col.blend_type = 'MULTIPLY'
    col.inputs['Factor'].default_value = 1.0
    col.inputs['A'].default_value = lin
    # tone as a grey colour
    comb = nt.nodes.new('ShaderNodeCombineColor')
    for i in range(3):
        nt.links.new(tone.outputs[0], comb.inputs[i])
    nt.links.new(comb.outputs[0], col.inputs['B'])
    em = nt.nodes.new('ShaderNodeEmission')
    nt.links.new(col.outputs['Result'], em.inputs['Color'])
    nt.links.new(em.outputs[0], out.inputs['Surface'])


def stuff_mat(name='stuff', color=(205, 205, 205), rough=0.6):
    """The part of a stuffable building that takes the material's colour: rendered light grey
    (RimWorld multiplies it by the stuff colour) and red in the mask."""
    m = mat(name, color, rough)
    m['stuff'] = 1
    return m


def srgb_to_lin(c):
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


# ----------------------------------------------------------------- primitives

# ----------------------------------------------------------------- belts

# VFE Factory's belt, read off their Conveyor_north.png: wide flat slats, each a light crown
# band and a darker band with a mid highlight in it. Painted, not lit - so a belt is a flat
# strip carrying this pattern as an emission texture, not a row of modelled rollers.
BELT_PERIOD = 0.25          # cells per slat
BELT_ROWS = ([(79, 83, 89)] * 4 + [(90, 96, 105)] * 4 + [(79, 83, 89)] * 8 + [(93, 100, 112)] * 2
             + [(97, 106, 119)] * 22 + [(62, 66, 72)] * 4)
_belt_mat = None


def belt_material():
    global _belt_mat
    if _belt_mat is not None and _belt_mat.name in bpy.data.materials:
        return _belt_mat
    import tempfile
    from PIL import Image
    path = os.path.join(tempfile.gettempdir(), 'sloppymods_belt_slats.png')
    tile = Image.new('RGB', (8, len(BELT_ROWS)))
    for y, c in enumerate(BELT_ROWS):
        for x in range(8):
            tile.putpixel((x, y), c)
    tile.save(path)
    img = bpy.data.images.load(path, check_existing=True)
    m = bpy.data.materials.new('belt_slats')
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new('ShaderNodeOutputMaterial')
    tex = nt.nodes.new('ShaderNodeTexImage')
    tex.image = img
    tex.interpolation = 'Closest'
    tex.extension = 'REPEAT'
    em = nt.nodes.new('ShaderNodeEmission')
    nt.links.new(tex.outputs['Color'], em.inputs['Color'])
    nt.links.new(em.outputs[0], out.inputs['Surface'])
    m['stuff'] = 0
    _belt_mat = m
    return m


def belt_strip(o, inward, along, d0, d1, half, z, name='belt'):
    """A flat belt from depth d0 to d1 along `inward` from origin o, `half` wide either side,
    at height z, with the slat pattern running along it. Kept out of the drawn lines."""
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    uv = bm.loops.layers.uv.new()
    corners = [(d0, -half), (d1, -half), (d1, half), (d0, half)]
    verts = [bm.verts.new((o[0] + inward[0] * d + along[0] * a, o[1] + inward[1] * d + along[1] * a, z))
             for d, a in corners]
    face = bm.faces.new(verts)
    face.normal_update()
    if face.normal.z < 0:
        face.normal_flip()
    for loop in face.loops:
        i = verts.index(loop.vert)
        d, a = corners[i]
        loop[uv].uv = ((a + half) / (2 * half), d / BELT_PERIOD)
    bm.to_mesh(me)
    bm.free()
    obj = bpy.data.objects.new(name, me)
    _no_lines_collection().objects.link(obj)
    obj.data.materials.append(belt_material())
    return obj


def _no_lines_collection():
    col = bpy.data.collections.get('NoLines')
    if col is None:
        col = bpy.data.collections.new('NoLines')
        bpy.context.scene.collection.children.link(col)
    return col


def _link(obj, material):
    bpy.context.scene.collection.objects.link(obj)
    if material is not None:
        obj.data.materials.append(material)
    return obj


def box(x0, y0, z0, x1, y1, z1, material, bevel=0.0, name='box'):
    """An axis-aligned box from corner to corner, optionally with rounded edges."""
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co.x = x0 + (v.co.x + 0.5) * (x1 - x0)
        v.co.y = y0 + (v.co.y + 0.5) * (y1 - y0)
        v.co.z = z0 + (v.co.z + 0.5) * (z1 - z0)
    if bevel > 0:
        bmesh.ops.bevel(bm, geom=list(bm.edges), offset=bevel, segments=1 if STYLE in ('flat', 'cel') else 3,
                        affect='EDGES', profile=0.5)
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = bevel > 0 and STYLE not in ('flat', 'cel')
    return _link(bpy.data.objects.new(name, me), material)


def cyl(cx, cy, z0, z1, r, material, seg=32, name='cyl', bevel=0.0, axis='Z', smooth=True):
    """A cylinder standing on z0 (axis Z) or lying along X / Y centred at height (z0+z1)/2
    with radius r - for a lying one z0/z1 give the extent along its axis instead."""
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=seg, radius1=r, radius2=r, depth=1.0)
    if bevel > 0:
        bmesh.ops.bevel(bm, geom=[e for e in bm.edges if len(e.link_faces) == 2 and
                                  abs(e.link_faces[0].normal.z) > 0.9 or
                                  (len(e.link_faces) == 2 and abs(e.link_faces[1].normal.z) > 0.9)],
                        offset=bevel, segments=2, affect='EDGES', profile=0.5)
    for v in bm.verts:
        z = v.co.z + 0.5
        if axis == 'Z':
            v.co = Vector((cx + v.co.x, cy + v.co.y, z0 + z * (z1 - z0)))
        elif axis == 'X':
            v.co = Vector((z0 + z * (z1 - z0), cx + v.co.y, cy + v.co.x))
        else:
            v.co = Vector((cx + v.co.x, z0 + z * (z1 - z0), cy + v.co.y))
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = smooth and abs(p.normal.dot(Vector((0, 0, 1) if axis == 'Z' else (1, 0, 0) if axis == 'X' else (0, 1, 0)))) < 0.9
    return _link(bpy.data.objects.new(name, me), material)


def prism(points, z0, z1, material, name='prism'):
    """A vertical extrusion of a 2D polygon (counter-clockwise points)."""
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bottom = [bm.verts.new((x, y, z0)) for x, y in points]
    top = [bm.verts.new((x, y, z1)) for x, y in points]
    bm.faces.new(list(reversed(bottom)))
    bm.faces.new(top)
    n = len(points)
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((bottom[i], bottom[j], top[j], top[i]))
    bm.normal_update()
    bm.to_mesh(me)
    bm.free()
    return _link(bpy.data.objects.new(name, me), material)


def torus(cx, cy, z, R, r, material, name='torus'):
    bpy.ops.mesh.primitive_torus_add(major_radius=R, minor_radius=r, location=(cx, cy, z),
                                     major_segments=32, minor_segments=12)
    obj = bpy.context.active_object
    obj.name = name
    obj.data.materials.append(material)
    for p in obj.data.polygons:
        p.use_smooth = True
    return obj


# ----------------------------------------------------------------- render

def _bake_transforms():
    bpy.context.view_layer.update()
    for obj in bpy.context.scene.objects:
        if obj.type != 'MESH':
            continue
        mw = obj.matrix_world.copy()
        obj.data.transform(mw)
        obj.matrix_world.identity()


def rotate_all(quarter_turns_cw, cx, cy):
    """Turn every mesh about (cx, cy) by quarter turns CLOCKWISE seen from above."""
    if quarter_turns_cw % 4 == 0:
        return
    _bake_transforms()
    a = -math.pi / 2 * quarter_turns_cw
    ca, sa = math.cos(a), math.sin(a)
    for obj in bpy.context.scene.objects:
        if obj.type != 'MESH':
            continue
        for v in obj.data.vertices:
            x, y = v.co.x - cx, v.co.y - cy
            v.co.x = cx + x * ca - y * sa
            v.co.y = cy + x * sa + y * ca


def shear_all():
    _bake_transforms()
    for obj in bpy.context.scene.objects:
        if obj.type != 'MESH':
            continue
        for v in obj.data.vertices:
            v.co.y += K * v.co.z
        obj.data.update()


def camera(cx, cy, draw_w, draw_h, ref_height, px_per_cell, supersample=2):
    """Straight-down orthographic camera over a draw_w x draw_h cell canvas centred on the
    footprint centre (cx, cy), with `ref_height` landing on the footprint."""
    scene = bpy.context.scene
    cam = bpy.data.cameras.new('Cam')
    cam.type = 'ORTHO'
    cam.ortho_scale = max(draw_w, draw_h)
    cam.clip_end = 200
    obj = bpy.data.objects.new('Cam', cam)
    scene.collection.objects.link(obj)
    obj.location = (cx, cy + K * ref_height, 50)
    scene.camera = obj
    scene.render.resolution_x = int(round(draw_w * px_per_cell * supersample))
    scene.render.resolution_y = int(round(draw_h * px_per_cell * supersample))
    scene.render.resolution_percentage = 100
    return obj


def _freestyle(supersample):
    """Drawn interior lines: creases and part borders, thin and dark grey (only the
    silhouette outline added in post is near-black)."""
    scene = bpy.context.scene
    scene.render.use_freestyle = True
    scene.render.line_thickness_mode = 'ABSOLUTE'
    scene.render.line_thickness = CEL_LINE_W * supersample
    fs = bpy.context.view_layer.freestyle_settings
    fs.crease_angle = math.radians(140)
    ls = fs.linesets[0] if fs.linesets else fs.linesets.new('lines')
    ls.select_by_visibility = True
    ls.select_by_edge_types = True
    ls.select_silhouette = True
    ls.select_border = True
    ls.select_crease = False
    # painted surfaces (belts) carry their own pattern and get no lines
    ls.select_by_collection = True
    ls.collection = _no_lines_collection()
    ls.collection_negation = 'EXCLUSIVE'
    if ls.linestyle is None:
        ls.linestyle = bpy.data.linestyles.new('cel_lines')
    ls.linestyle.color = tuple(srgb_to_lin(c / 255.0) for c in CEL_LINE)
    ls.linestyle.thickness = CEL_LINE_W * supersample


def render_to(path):
    bpy.context.scene.render.filepath = path
    bpy.ops.render.render(write_still=True)


def mask_pass():
    """Swap every material for flat red (stuff) or black (everything else)."""
    red = mat('_mask_red', (255, 0, 0), emit=True)
    black = mat('_mask_black', (0, 0, 0), emit=True)
    for obj in bpy.context.scene.objects:
        if obj.type != 'MESH':
            continue
        for i, m in enumerate(obj.data.materials):
            obj.data.materials[i] = red if (m is not None and m.get('stuff', 0)) else black
    scene = bpy.context.scene
    scene.cycles.samples = 8
    scene.cycles.use_denoising = False


def height_pass():
    """Swap every material for emission = height (z / 2), rendered raw: a height map for the
    drop shadows the flat style draws in post."""
    m = bpy.data.materials.new('_height')
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new('ShaderNodeOutputMaterial')
    geo = nt.nodes.new('ShaderNodeNewGeometry')
    sep = nt.nodes.new('ShaderNodeSeparateXYZ')
    nt.links.new(geo.outputs['Position'], sep.inputs[0])
    half = nt.nodes.new('ShaderNodeMath')
    half.operation = 'MULTIPLY'
    half.inputs[1].default_value = 0.5
    nt.links.new(sep.outputs['Z'], half.inputs[0])
    comb = nt.nodes.new('ShaderNodeCombineColor')
    for i in range(3):
        nt.links.new(half.outputs[0], comb.inputs[i])
    em = nt.nodes.new('ShaderNodeEmission')
    nt.links.new(comb.outputs[0], em.inputs['Color'])
    nt.links.new(em.outputs[0], out.inputs['Surface'])
    for obj in bpy.context.scene.objects:
        if obj.type == 'MESH':
            for i in range(len(obj.data.materials)):
                obj.data.materials[i] = m
    scene = bpy.context.scene
    scene.view_settings.view_transform = 'Raw'
    scene.cycles.samples = 4
    scene.cycles.use_denoising = False


SHADOW_STRENGTH = 0.26      # how dark a drop shadow is
SHADOW_REACH = 0.60         # shadow length per unit of height (cells)


def drop_shadows(rgba, height_png, px_per_cell):
    """Soft shadows cast down and to the right (light from the upper left), from a height map.
    Only drawn on the building itself: the ground shadow is RimWorld's own."""
    from PIL import Image, ImageFilter
    hm = Image.open(height_png)
    hm = hm.resize(rgba.size, Image.BILINEAR)
    H = np.asarray(hm.convert('RGBA'), dtype=np.float32)[..., 0] / 255.0 * 2.0
    a = np.asarray(rgba).astype(np.float32)
    alpha = a[..., 3] / 255.0
    H = np.where(alpha > 0.5, H, 0.0)
    h, w = H.shape
    sh = np.zeros_like(H)
    reach = int(H.max() * SHADOW_REACH * px_per_cell) + 2
    for k in range(1, reach):
        d = k * 1.414 / px_per_cell
        occ = np.zeros_like(H)
        occ[k:, k:] = H[:-k, :-k]
        drop = occ - d / SHADOW_REACH - H
        sh = np.maximum(sh, np.clip(drop / 0.04, 0, 1))
    shimg = Image.fromarray((sh * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(px_per_cell / 64.0))
    sh = np.asarray(shimg).astype(np.float32) / 255.0
    a[..., :3] *= (1.0 - SHADOW_STRENGTH * sh)[..., None]
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8), 'RGBA')


# ----------------------------------------------------------------- post

def finish(raw_path, out_path, supersample=2, outline_px=3, mask=False, height_png=None, px_per_cell=128):
    """Downsample the supersampled render and draw the dark outline round the silhouette."""
    from PIL import Image, ImageFilter
    im = Image.open(raw_path).convert('RGBA')
    w, h = im.size
    small = im.resize((w // supersample, h // supersample), Image.LANCZOS)
    if height_png and not mask:
        small = drop_shadows(small, height_png, px_per_cell)
    if mask:
        a = np.asarray(small).astype(np.float32)
        rgb = np.where(a[..., :1] > 127, [255, 0, 0], [0, 0, 0]).astype(np.uint8)
        out = np.dstack([rgb, np.full(a.shape[:2], 255, np.uint8)])
        Image.fromarray(out, 'RGBA').save(out_path)
        return
    if outline_px > 0:
        alpha = small.split()[3]
        solid = alpha.point(lambda v: 255 if v > 90 else 0)
        grown = solid.filter(ImageFilter.MaxFilter(outline_px * 2 + 1))
        grown = grown.filter(ImageFilter.GaussianBlur(0.6))
        ring = Image.new('RGBA', small.size, OUTLINE + (0,))
        ring.putalpha(grown)
        ring.alpha_composite(small)
        small = ring
    small.save(out_path)


def render_building(build, out_base, draw_w, draw_h, fp_w, fp_h, ref_height, px_per_cell,
                    rotations, supersample=2, outline_px=3, masks=False, tmp='/tmp', samples=None, style='lit'):
    """Build the model once per rotation and render it.

    `build()` makes the model with its footprint from (0,0) to (fp_w, fp_h), facing north.
    `rotations` maps a file suffix (north/east/south) to quarter turns clockwise. East's
    canvas is the north canvas turned on its side.
    """
    global STYLE
    STYLE = style
    written = []
    for suffix, turns in rotations.items():
        for want_mask in ([False, True] if masks else [False]):
            reset()
            _mats.clear()
            if style in ('flat', 'cel'):
                bpy.context.scene.world.node_tree.nodes['Background'].inputs['Strength'].default_value = 0.0
                bpy.data.objects['Sun'].hide_render = True
            if style == 'cel':
                _freestyle(supersample)
            if samples:
                bpy.context.scene.cycles.samples = samples
            build()
            rotate_all(turns, fp_w / 2, fp_h / 2)
            shear_all()
            odd = turns % 2 == 1
            cw, ch = (draw_h, draw_w) if odd else (draw_w, draw_h)
            camera(fp_w / 2, fp_h / 2, cw, ch, ref_height, px_per_cell, supersample)
            if want_mask:
                mask_pass()
            raw = os.path.join(tmp, f'raw_{os.path.basename(out_base)}_{suffix or "single"}{"m" if want_mask else ""}.png')
            render_to(raw)
            hraw = None
            if style in ('flat', 'cel') and not want_mask:
                hraw = raw.replace('.png', '_height.png')
                height_pass()
                render_to(hraw)
            out = f'{out_base}_{suffix}{"m" if want_mask else ""}.png' if suffix else f'{out_base}.png'
            finish(raw, out, supersample, outline_px, mask=want_mask, height_png=hraw, px_per_cell=px_per_cell)
            written.append(out)
    return written
