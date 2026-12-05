"""The industrial repair centre, modelled in VFE Factory's style.

Footprint 5x5 drawn at 6x6 (one cell larger, as VFE Factory's machines are), 128 px a cell.
Built facing NORTH: the intake edge is the top.

Square on square: a low base deck, and on it a raised 3x3 CORE that houses the machinery
(a slot down its middle where the work passes under a gantry, hoppers, tanks, motor
housings). Every bay is a roller belt on the base deck that runs into a CHAMBER - a block on
the core's side the belt disappears under - the way VFE's ports feed their machines.

The bays sit on exactly the cells MenderSpots reads (Source/Art/verify_spots.py checks the
rendered PNGs):

  intake edge (top)     green - CYAN - green      x = 1, 2, 3
  each flank            green x3                  rows z = 3, 2, 1 (counting up from the bottom)
  output edge (bottom)  red - ORANGE - red        x = 1, 2, 3

Colours are the TOP-face tones, read off VFE's machining bay; the flat shader darkens bevels to
~0.8 and fronts to ~0.5 of them, as theirs are. Rails and chevrons are emission (exact colour).
"""
import bpy

from render3d import box, cyl, mat, prism

W = H = 5
REF = 0.07          # rail top height: lands on the footprint
BASE = 0.18         # base deck height
CORE0, CORE1 = 1.0, 4.0     # the raised core's square
CORE_H = 0.50       # core height above the base deck
TOP = BASE + CORE_H
BED = 0.035
BED_HALF = 0.609 / 2
RAIL_W = 0.055
CUT_HALF = 0.40
LIP = 0.06
CHAMFER = 0.30
ROLLER_R = 0.0625
CH_OUT = 0.30       # how far a chamber stands out from the core
CH_LOW = 0.13       # gap under a chamber the belt runs into (above the base deck)
CH_H = 0.40         # chamber height above the base deck

RAIL = {'green': (91, 175, 94), 'cyan': (72, 168, 178), 'orange': (175, 120, 65), 'red': (184, 78, 70)}


def M():
    return {
        'deck': mat('deck', (100, 100, 100)),
        'panel': mat('panel', (88, 80, 75)),
        'core': mat('core', (112, 112, 114)),
        'chamber': mat('chamber', (96, 96, 98)),
        'dark': mat('dark', (40, 40, 42)),
        'light': mat('light', (150, 146, 144)),
        'edge': mat('edge', (166, 166, 166)),
        'port': mat('port', (138, 134, 132)),
        'teal': mat('teal', (48, 88, 100)),
        'teal_dark': mat('teal_dark', (28, 50, 58)),
        'roller': mat('roller', (92, 99, 110)),
        'bed': mat('bed', (44, 46, 50)),
        'slat': mat('slat', (70, 70, 72)),
        'accent': mat('accent', (175, 120, 65)),
        'light_g': mat('light_green', (110, 230, 120), emit=True),
        'light_a': mat('light_amber', (250, 190, 80), emit=True),
    }


def octagon(x0, y0, x1, y1, c):
    return [(x0 + c, y0), (x1 - c, y0), (x1, y0 + c), (x1, y1 - c), (x1 - c, y1), (x0 + c, y1), (x0, y1 - c), (x0, y0 + c)]


def bays():
    """(edge, cell index along the edge, colour, flows_in) for every bay."""
    out = [('N', 1, 'green', True), ('N', 2, 'cyan', True), ('N', 3, 'green', True),
           ('S', 1, 'red', False), ('S', 2, 'orange', False), ('S', 3, 'red', False)]
    for z in (3, 2, 1):
        out += [('W', z, 'green', True), ('E', z, 'green', True)]
    return out


def frame_of(edge, idx):
    """Origin on the footprint edge at the bay's centre, inward unit vector, along unit vector."""
    if edge == 'N':
        return (idx + 0.5, H), (0, -1), (1, 0)
    if edge == 'S':
        return (idx + 0.5, 0), (0, 1), (1, 0)
    if edge == 'W':
        return (0, idx + 0.5), (1, 0), (0, 1)
    return (W, idx + 0.5), (-1, 0), (0, 1)


def rect(o, inward, along, d0, d1, a0, a1):
    xs = [o[0] + inward[0] * d + along[0] * a for d in (d0, d1) for a in (a0, a1)]
    ys = [o[1] + inward[1] * d + along[1] * a for d in (d0, d1) for a in (a0, a1)]
    return min(xs), min(ys), max(xs), max(ys)


def rollers(o, inward, along, d0, d1, z, m, half=BED_HALF):
    n = max(1, int(round((d1 - d0) / (2 * ROLLER_R))))
    for i in range(n):
        d = d0 + (i + 0.5) * (d1 - d0) / n
        cx, cy = o[0] + inward[0] * d, o[1] + inward[1] * d
        if along[0]:
            cyl(cy, z, cx - half, cx + half, ROLLER_R, m['roller'], seg=8, axis='X', name='roller', smooth=False)
        else:
            cyl(cx, z, cy - half, cy + half, ROLLER_R, m['roller'], seg=8, axis='Y', name='roller', smooth=False)


def chevron(o, inward, along, d, col, point_in, z):
    cm = mat('chev_' + col, RAIL[col], emit=True)
    s = 0.11
    tip = s if point_in else -s
    pts = [(d + tip, 0.0), (d - tip, -0.14), (d - tip * 0.3, 0.0), (d - tip, 0.14)]
    world = [(o[0] + inward[0] * dd + along[0] * aa, o[1] + inward[1] * dd + along[1] * aa) for dd, aa in pts]
    area = sum(world[i][0] * world[(i + 1) % 4][1] - world[(i + 1) % 4][0] * world[i][1] for i in range(4))
    if area < 0:
        world.reverse()
    prism(world, z, z + 0.01, cm, 'chevron')


def cut(target, cutters):
    bpy.context.view_layer.objects.active = target
    for c in cutters:
        mod = target.modifiers.new('cut', 'BOOLEAN')
        mod.operation = 'DIFFERENCE'
        mod.solver = 'EXACT'
        mod.object = c
        bpy.ops.object.modifier_apply(modifier=mod.name)


def base_deck(m):
    deck = prism(octagon(0, 0, W, H, CHAMFER), 0.0, BASE, m['deck'], 'base')
    cutters = []
    for edge, idx, col, flows_in in bays():
        o, inward, along = frame_of(edge, idx)
        x0, y0, x1, y1 = rect(o, inward, along, -0.3, 1.25, -CUT_HALF, CUT_HALF)
        cutters.append(box(x0, y0, BED - 0.05, x1, y1, BASE + 0.1, None, name='cut'))
    cut(deck, cutters)
    for c in cutters:
        bpy.data.objects.remove(c, do_unlink=True)
    # brownish panels in the four free corners, as VFE inset their decks
    for (x0, y0) in ((0.08, 0.08), (4.08, 0.08), (0.08, 4.08), (4.08, 4.08)):
        prism(octagon(x0, y0, x0 + 0.84, y0 + 0.84, 0.16), BASE, BASE + 0.004, m['panel'], 'panel')


def bay(edge, idx, col, flows_in, m):
    o, inward, along = frame_of(edge, idx)
    d_end = 1.2                                  # runs on under the chamber
    x0, y0, x1, y1 = rect(o, inward, along, -LIP, d_end, -CUT_HALF, CUT_HALF)
    box(x0, y0, 0.0, x1, y1, BED - 0.03, m['bed'], name='bed')
    rollers(o, inward, along, -LIP, d_end, BED - 0.03, m)
    rail = mat('rail_' + col, RAIL[col], emit=True)
    for side in (-1, 1):
        a0, a1 = sorted((side * BED_HALF, side * (BED_HALF + RAIL_W)))
        rx0, ry0, rx1, ry1 = rect(o, inward, along, -LIP, d_end, a0, a1)
        box(rx0, ry0, 0.0, rx1, ry1, REF, rail, name='rail')
        # the port's grey cheek outside the rail, standing a little proud of the deck
        c0, c1 = sorted((side * CUT_HALF, side * (CUT_HALF + 0.07)))
        cx0, cy0, cx1, cy1 = rect(o, inward, along, -LIP, 1.0 - CH_OUT, c0, c1)
        box(cx0, cy0, 0.0, cx1, cy1, BASE + 0.035, m['port'], bevel=0.012, name='cheek')
    chevron(o, inward, along, 0.30, col, flows_in, BED + 0.035)
    chamber(o, inward, along, m)


def chamber(o, inward, along, m):
    """A block on the core's side the belt runs in under: a lintel over the belt on two cheeks."""
    d0, d1 = 1.0 - CH_OUT, 1.05
    hw = CUT_HALF + 0.08
    x0, y0, x1, y1 = rect(o, inward, along, d0, d1, -hw, hw)
    box(x0, y0, BASE + CH_LOW, x1, y1, BASE + CH_H, m['chamber'], bevel=0.04, name='chamber')
    for side in (-1, 1):
        a0, a1 = sorted((side * CUT_HALF, side * hw))
        cx0, cy0, cx1, cy1 = rect(o, inward, along, d0, d1, a0, a1)
        box(cx0, cy0, 0.0, cx1, cy1, BASE + CH_LOW + 0.01, m['chamber'], name='chamber_cheek')
    # a light frame strip along the chamber's outer edge, and the dark mouth under it
    fx0, fy0, fx1, fy1 = rect(o, inward, along, d0 + 0.03, d0 + 0.09, -hw + 0.06, hw - 0.06)
    box(fx0, fy0, BASE + CH_H, fx1, fy1, BASE + CH_H + 0.012, m['light'], name='chamber_strip')
    mx0, my0, mx1, my1 = rect(o, inward, along, d0 + 0.02, d1, -CUT_HALF, CUT_HALF)
    box(mx0, my0, BED + 0.04, mx1, my1, BASE + CH_LOW, m['dark'], name='chamber_mouth')


def core(m):
    c = box(CORE0, CORE0, BASE - 0.01, CORE1, CORE1, TOP, m['core'], bevel=0.07, name='core')
    # the slot down the middle where the work passes, under the gantry
    slot = box(2.5 - 0.36, 1.30, TOP - 0.22, 2.5 + 0.36, 3.70, TOP + 0.2, None, name='slot_cut')
    cut(c, [slot])
    bpy.data.objects.remove(slot, do_unlink=True)
    box(2.5 - 0.36, 1.30, TOP - 0.24, 2.5 + 0.36, 3.70, TOP - 0.22, m['bed'], name='slot_floor')
    o = (2.5, 1.30)
    rollers(o, (0, 1), (1, 0), 0.0, 2.40, TOP - 0.24, m, half=0.30)
    for x0 in (2.5 - 0.42, 2.5 + 0.36):
        box(x0, 1.26, TOP, x0 + 0.06, 3.74, TOP + 0.03, m['edge'], name='slot_edge')


def gantry(m):
    y0, y1 = 2.28, 2.72
    for x0 in (1.98, 2.90):
        box(x0, y0, TOP, x0 + 0.12, y1, TOP + 0.34, m['light'], bevel=0.02, name='gantry_post')
    box(1.94, y0 + 0.02, TOP + 0.34, 3.06, y1 - 0.02, TOP + 0.44, m['light'], bevel=0.03, name='gantry_bridge')
    box(2.30, y0 - 0.02, TOP + 0.20, 2.70, y1 + 0.02, TOP + 0.50, m['chamber'], bevel=0.035, name='head')
    box(2.34, y0 + 0.16, TOP + 0.50, 2.66, y0 + 0.22, TOP + 0.51, m['accent'], name='head_stripe')
    cyl(2.5, 2.5, TOP - 0.10, TOP + 0.20, 0.04, m['edge'], seg=12, name='spindle')


def hopper(x0, y0, x1, y1, h, m):
    t = 0.07
    box(x0, y0, TOP, x1, y1, TOP + h * 0.3, m['teal'], bevel=0.02, name='hopper_floor')
    for (a, b, c, d) in ((x0, y0, x1, y0 + t), (x0, y1 - t, x1, y1), (x0, y0, x0 + t, y1), (x1 - t, y0, x1, y1)):
        box(a, b, TOP, c, d, TOP + h, m['teal'], bevel=0.015, name='hopper_wall')
    box(x0 + t, y0 + t, TOP + h * 0.3, x1 - t, y1 - t, TOP + h * 0.32, m['teal_dark'], name='hopper_well')


def tank(cx, cy, r, h, m):
    cyl(cx, cy, TOP, TOP + h, r, m['teal'], seg=40, bevel=0.025, name='tank')
    cyl(cx, cy, TOP + h * 0.5, TOP + h * 0.6, r + 0.012, m['teal_dark'], seg=40, name='tank_band')
    cyl(cx, cy, TOP + h, TOP + h + 0.04, r * 0.45, m['light'], seg=24, bevel=0.01, name='tank_cap')
    cyl(cx + r * 0.55, cy + r * 0.35, TOP + h, TOP + h + 0.02, 0.035, m['light_g'], seg=12, name='tank_light')


def motor(x0, y0, x1, y1, m):
    box(x0, y0, TOP, x1, y1, TOP + 0.22, m['light'], bevel=0.04, name='motor')
    for i in range(3):
        yy = y0 + 0.18 + i * 0.09
        box(x0 + 0.12, yy, TOP + 0.22, x1 - 0.12, yy + 0.04, TOP + 0.23, m['slat'], name='motor_vent')


def corner_unit(x0, y0, m):
    pts = octagon(x0 + 0.18, y0 + 0.18, x0 + 0.70, y0 + 0.70, 0.12)
    prism(pts, BASE, BASE + 0.24, m['light'], 'corner_unit')
    prism(octagon(x0 + 0.27, y0 + 0.27, x0 + 0.61, y0 + 0.61, 0.08), BASE + 0.24, BASE + 0.26, m['port'], 'corner_cap')


def build():
    m = M()
    base_deck(m)
    for spec in bays():
        bay(*spec, m)
    core(m)
    gantry(m)
    hopper(1.22, 3.05, 1.96, 3.80, 0.34, m)
    hopper(3.04, 3.05, 3.78, 3.80, 0.34, m)
    tank(1.60, 1.60, 0.32, 0.36, m)
    tank(3.40, 1.60, 0.32, 0.36, m)
    motor(1.20, 2.08, 1.96, 2.86, m)
    motor(3.04, 2.08, 3.80, 2.86, m)
    for (x0, y0) in ((0.08, 0.08), (4.08, 0.08), (0.08, 4.08), (4.08, 4.08)):
        corner_unit(x0, y0, m)
