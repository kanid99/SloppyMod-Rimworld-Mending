"""Render the industrial repair centre (north, east, south) into Textures/.

North is the model as built (intake up), east a quarter turn clockwise, south a half turn;
RimWorld mirrors east for west. Check the result with:

    python3 Source/Art/verify_spots.py flipped
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import render3d
import repair_center

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..'))
OUT = os.path.join(ROOT, 'Textures', 'Things', 'Building', 'Production', 'AutomatedMender')
TMP = os.environ.get('ART_TMP', '/tmp')


def main(which=None):
    rots = {'north': 0, 'east': 1, 'south': 2}
    if which:
        rots = {which: rots[which]}
    files = render3d.render_building(repair_center.build, OUT, 6, 6, 5, 5, repair_center.REF, 128,
                                     rots, tmp=TMP, outline_px=5, style='flat')
    print('\n'.join(files))


if __name__ == '__main__':
    main(*(sys.argv[1:2] or [None]))
