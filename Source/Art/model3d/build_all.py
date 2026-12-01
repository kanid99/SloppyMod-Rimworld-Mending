"""Render every 3D-modelled building sprite of this mod into Textures/ (needs `bpy`)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import render3d
import feed_port
import build_benches3d
import build_repair_center3d

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..'))
OUT = os.path.join(ROOT, 'Textures', 'Things', 'Building', 'Production')
TMP = os.environ.get('ART_TMP', '/tmp')

if __name__ == '__main__':
    build_benches3d.main()
    build_repair_center3d.main()
    render3d.render_building(feed_port.build, os.path.join(OUT, 'MendingFeedPort'), 1, 1, 1, 1, feed_port.REF, 192,
                             {'': 0}, tmp=TMP, outline_px=3, style='cel')
