"""The industrial repair centre, modelled.

Footprint 5x5 drawn at 6x6 (one cell larger, as VFE Factory's machines are), 128 px a cell.
Built facing NORTH: the intake edge is the top. The bays sit on exactly the cells
MenderSpots reads (Source/Art/verify_spots.py checks the rendered PNGs):

  intake edge (top)     green - CYAN - green      x = 1, 2, 3
  each flank            green x3                  rows z = 3, 2, 1 (counting up from the bottom)
  output edge (bottom)  red - ORANGE - red        x = 1, 2, 3

Each bay is a roller channel cut into the deck with a coloured rail either side. The rails
are emission, so their colour is exact whatever the light, and their tops are at REF - the
height that lands on the footprint - so they sit where the checker samples them.
"""
import math

import bpy

from render3d import box, cyl, mat, prism

W = H = 5
REF = 0.07          # rail top height: the footprint height
DECK = 0.20         # chassis deck height
BED = 0.035         # roller bed height inside a channel
BED_HALF = 0.609 / 2
RAIL_W = 0.055
CUT_HALF = 0.40     # channel cut half-width (rails sit inside it, clear of the deck walls)
BAY_IN = 0.72       # how far a bay runs in from the edge
LIP = 0.06          # how far its lip stands out past the footprint
CHAMFER = 0.30
ROLLER_R = 0.0625    # touching rollers: the trough between two is the only line
RIM = 0.16           # width of the raised frame round the deck
PANEL_DROP = 0.04    # how far the deck panel sits below the frame

RAIL = {'green': (91, 175, 94), 'cyan': (72, 168, 178), 'orange': (175, 120, 65), 'red': (184, 78, 70)}


def M():
    # Muted VFE Factory palette (read off their assembler / machining bay): a dark grey frame, a
    # brownish recessed deck, light warm-grey machinery, one desaturated teal accent.
    return {
        'rim': mat('rim', (104, 104, 106), 0.6),
        'deck': mat('deck', (106, 97, 90), 0.6),
        'deck_dark': mat('deck_dark', (78, 74, 72), 0.6),
        'housing': mat('housing', (170, 166, 162), 0.5),
        'housing_top': mat('housing_top', (184, 180, 176), 0.45),
        'casing': mat('casing', (128, 128, 130), 0.55),
        'teal': mat('teal', (58, 104, 114), 0.45),
        'teal_dark': mat('teal_dark', (34, 62, 70), 0.5),
        'roller': mat('roller', (100, 106, 118), 0.35),
        'bed': mat('bed', (40, 42, 46), 0.7),
        'port': mat('port', (126, 126, 128), 0.5),
        'slat': mat('slat', (74, 74, 78), 0.6),
        'face': mat('face', (74, 70, 68), 0.6),
        'steel': mat('steel_rc', (170, 172, 176), 0.3),
        'accent': mat('accent_orange', (206, 128, 50), 0.45),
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
    """Axis-aligned rectangle in a bay's frame: d along `inward`, a along `along`."""
    xs = [o[0] + inward[0] * d + along[0] * a for d in (d0, d1) for a in (a0, a1)]
    ys = [o[1] + inward[1] * d + along[1] * a for d in (d0, d1) for a in (a0, a1)]
    return min(xs), min(ys), max(xs), max(ys)


def channel(o, inward, along, d0, d1, m, rail_col=None, chevron=None):
    """Roller bed and rails from depth d0 to d1 (cells in from the edge)."""
    x0, y0, x1, y1 = rect(o, inward, along, d0, d1, -CUT_HALF, CUT_HALF)
    box(x0, y0, 0.0, x1, y1, BED - 0.012, m['bed'], name='bed')
    # rollers across the channel, one every eighth of a cell
    n = int(round((d1 - d0) / 0.125))
    for i in range(n):
        d = d0 + (i + 0.5) * (d1 - d0) / n
        cx, cy = o[0] + inward[0] * d, o[1] + inward[1] * d
        if along[0]:
            cyl(cy, BED - 0.03, cx - BED_HALF, cx + BED_HALF, ROLLER_R, m['roller'], seg=8, axis='X', name='roller', smooth=False)
        else:
            cyl(cx, BED - 0.03, cy - BED_HALF, cy + BED_HALF, ROLLER_R, m['roller'], seg=8, axis='Y', name='roller', smooth=False)
    rail = mat('rail_' + rail_col, RAIL[rail_col], emit=True) if rail_col else m['slat']
    for side in (-1, 1):
        a0 = side * BED_HALF
        a1 = side * (BED_HALF + RAIL_W)
        rx0, ry0, rx1, ry1 = rect(o, inward, along, d0, d1, min(a0, a1), max(a0, a1))
        box(rx0, ry0, 0.0, rx1, ry1, REF, rail, name='rail')
    if chevron:
        col, d, point_in = chevron
        cm = mat('chev_' + col, RAIL[col], emit=True)
        s = 0.11
        tip = s if point_in else -s
        pts = [(d + tip, 0.0), (d - tip, -0.14), (d - tip * 0.3, 0.0), (d - tip, 0.14)]
        world = [(o[0] + inward[0] * dd + along[0] * aa, o[1] + inward[1] * dd + along[1] * aa) for dd, aa in pts]
        # keep counter-clockwise for prism()
        area = sum(world[i][0] * world[(i + 1) % 4][1] - world[(i + 1) % 4][0] * world[i][1] for i in range(4))
        if area < 0:
            world.reverse()
        prism(world, BED + 0.035, BED + 0.045, cm, 'chevron')


def deck_with_cuts(m):
    """A raised dark frame round a recessed brownish panel, as VFE's machines are built."""
    panel = prism(octagon(0, 0, W, H, CHAMFER), 0.0, DECK - PANEL_DROP, m['deck'], 'deck_panel')
    ring = prism(octagon(0, 0, W, H, CHAMFER), 0.0, DECK, m['rim'], 'deck_rim')
    inner = prism(octagon(RIM, RIM, W - RIM, H - RIM, CHAMFER), -0.1, DECK + 0.1, None, 'rim_hole')
    cutters = [inner]
    for edge, idx, col, flows_in in bays():
        o, inward, along = frame_of(edge, idx)
        x0, y0, x1, y1 = rect(o, inward, along, -0.3, BAY_IN, -CUT_HALF, CUT_HALF)
        cutters.append(box(x0, y0, BED - 0.05, x1, y1, DECK + 0.1, None, name='cut'))
    cutters.append(box(2.5 - CUT_HALF, -0.3, BED - 0.05, 2.5 + CUT_HALF, H + 0.3, DECK + 0.1, None, name='cut'))
    for target, cuts in ((ring, cutters), (panel, cutters[1:])):
        bpy.context.view_layer.objects.active = target
        for c in cuts:
            mod = target.modifiers.new('cut', 'BOOLEAN')
            mod.operation = 'DIFFERENCE'
            mod.solver = 'EXACT'
            mod.object = c
            bpy.ops.object.modifier_apply(modifier=mod.name)
    for c in cutters:
        bpy.data.objects.remove(c, do_unlink=True)
    # each bay gets a grey port frame round its mouth, standing on the rim like VFE's ports
    for edge, idx, col, flows_in in bays():
        o, inward, along = frame_of(edge, idx)
        for side in (-1, 1):
            a0, a1 = sorted((side * CUT_HALF, side * (CUT_HALF + 0.07)))
            x0, y0, x1, y1 = rect(o, inward, along, -LIP, BAY_IN, a0, a1)
            box(x0, y0, 0.0, x1, y1, DECK + 0.03, m['port'], bevel=0.012, name='port_cheek')


def housing(x0, y0, x1, y1, h, m, top='housing_top', vents=True):
    box(x0, y0, DECK, x1, y1, DECK + h, m['housing'], bevel=0.035, name='housing')
    box(x0 + 0.06, y0 + 0.06, DECK + h, x1 - 0.06, y1 - 0.06, DECK + h + 0.025, m[top], bevel=0.02, name='housing_lid')
    if vents:
        for i in range(3):
            yy = y0 + 0.16 + i * 0.06
            box(x0 + 0.12, yy, DECK + h + 0.025, x0 + 0.34, yy + 0.025, DECK + h + 0.032, m['slat'], name='vent')


def hopper(x0, y0, x1, y1, h, m):
    """An open-topped teal bin: walls round a dark well."""
    t = 0.07
    base = DECK
    box(x0, y0, base, x1, y1, base + h * 0.35, m['teal'], bevel=0.02, name='hopper_floor')
    for (a, b, c, d) in ((x0, y0, x1, y0 + t), (x0, y1 - t, x1, y1), (x0, y0, x0 + t, y1), (x1 - t, y0, x1, y1)):
        box(a, b, base, c, d, base + h, m['teal'], bevel=0.015, name='hopper_wall')
    box(x0 + t, y0 + t, base + h * 0.35, x1 - t, y1 - t, base + h * 0.37, m['teal_dark'], name='hopper_well')


def tank(cx, cy, r, h, m):
    cyl(cx, cy, DECK, DECK + h, r, m['teal'], seg=48, bevel=0.03, name='tank')
    cyl(cx, cy, DECK + h * 0.55, DECK + h * 0.62, r + 0.015, m['teal_dark'], seg=48, name='tank_band')
    cyl(cx, cy, DECK + h, DECK + h + 0.04, r * 0.45, m['housing_top'], seg=32, bevel=0.01, name='tank_cap')
    cyl(cx + r * 0.55, cy + r * 0.3, DECK + h, DECK + h + 0.03, 0.04, m['light_g'], seg=16, name='tank_light')


def gantry(m):
    y0, y1 = 2.15, 2.85
    # dark working face under the bridge, either side of the belt
    box(1.30, y0 - 0.15, DECK, 2.5 - CUT_HALF, y1 + 0.15, DECK + 0.01, m['face'], name='face')
    box(2.5 + CUT_HALF, y0 - 0.15, DECK, 3.70, y1 + 0.15, DECK + 0.01, m['face'], name='face')
    for x0 in (1.30, 3.35):
        box(x0, y0, DECK, x0 + 0.35, y1, DECK + 0.78, m['housing'], bevel=0.03, name='gantry_post')
    box(1.26, y0 + 0.08, DECK + 0.78, 3.74, y1 - 0.08, DECK + 0.92, m['housing'], bevel=0.035, name='gantry_bridge')
    box(1.40, y0 + 0.16, DECK + 0.92, 3.60, y1 - 0.16, DECK + 0.94, m['slat'], name='gantry_track')
    # tool head on the centre line, over the belt
    box(2.28, y0 + 0.02, DECK + 0.62, 2.72, y1 - 0.02, DECK + 1.00, m['casing'], bevel=0.03, name='head')
    box(2.33, y0 + 0.10, DECK + 1.00, 2.67, y1 - 0.10, DECK + 1.02, m['housing_top'], name='head_top')
    box(2.33, y0 + 0.30, DECK + 1.02, 2.67, y0 + 0.36, DECK + 1.03, m['accent'], name='head_stripe')
    cyl(2.5, 2.5, DECK + 0.40, DECK + 0.62, 0.05, m['steel'], seg=16, name='spindle')
    for x in (1.42, 3.58):
        cyl(x, y1 - 0.14, DECK + 0.92, DECK + 0.95, 0.03, m['light_a'], seg=12, name='gantry_light')


def flank_casing(x0, x1, m):
    box(x0, 1.05, DECK, x1, 3.95, DECK + 0.30, m['casing'], bevel=0.03, name='flank')
    for i in range(3):
        yc = 1.5 + i
        for k in range(4):
            yy = yc - 0.15 + k * 0.08
            box(x0 + 0.07, yy, DECK + 0.30, x1 - 0.07, yy + 0.035, DECK + 0.31, m['slat'], name='flank_slat')


def build():
    m = M()
    deck_with_cuts(m)
    # bay channels and lips
    for edge, idx, col, flows_in in bays():
        o, inward, along = frame_of(edge, idx)
        channel(o, inward, along, -LIP, BAY_IN, m, rail_col=col, chevron=(col, 0.30, flows_in))
    # the through-belt inside the machine (plain rails), between the intake and output bays
    o, inward, along = frame_of('S', 2)
    channel(o, inward, along, BAY_IN, H - BAY_IN, m)
    # structures, mirror-symmetric about x = 2.5
    for (x0, x1) in ((0.12, 0.88), (4.12, 4.88)):
        housing(x0 + 0.06, 4.12, x1, 4.84, 0.42, m)
        housing(x0 + 0.06, 0.16, x1, 0.88, 0.42, m)
    flank_casing(0.78, 1.16, m)
    flank_casing(3.84, 4.22, m)
    hopper(1.18, 3.20, 1.86, 4.22, 0.50, m)
    hopper(3.14, 3.20, 3.82, 4.22, 0.50, m)
    tank(1.55, 1.30, 0.36, 0.62, m)
    tank(3.45, 1.30, 0.36, 0.62, m)
    gantry(m)
    # a low guard either side of the through-belt where nothing else stands
    for x0 in (2.5 - CUT_HALF - 0.06, 2.5 + CUT_HALF):
        box(x0, 0.78, DECK, x0 + 0.06, 2.0, DECK + 0.05, m['deck_dark'], name='guard')
        box(x0, 3.0, DECK, x0 + 0.06, 4.22, DECK + 0.05, m['deck_dark'], name='guard')
