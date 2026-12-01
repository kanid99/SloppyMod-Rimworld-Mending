"""Render both mending benches (all rotations, art and stuff masks) into Textures/."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import render3d
import benches

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..'))
OUT = os.path.join(ROOT, 'Textures', 'Things', 'Building', 'Production')
TMP = os.environ.get('ART_TMP', '/tmp')

# South is the north render again: the worker side stays toward the camera, as vanilla's
# benches do. East is the model turned a quarter clockwise (worker on the west); RimWorld
# mirrors east for west.
ROT = {'north': 0, 'east': 1}


def main(only=None, samples=None):
    for name, build in (('TableMending_Manual', benches.build_manual), ('TableMending_Electric', benches.build_electric)):
        if only and only not in name:
            continue
        files = render3d.render_building(build, os.path.join(OUT, name), 3.5, 1.5, 3, 1, benches.TOP, 192,
                                         ROT, masks=True, tmp=TMP, outline_px=3, samples=samples, style='cel')
        import shutil
        for suffix in ('', 'm'):
            shutil.copyfile(os.path.join(OUT, f'{name}_north{suffix}.png'), os.path.join(OUT, f'{name}_south{suffix}.png'))
        print('\n'.join(files))


if __name__ == '__main__':
    main(*(sys.argv[1:2] or [None]))
