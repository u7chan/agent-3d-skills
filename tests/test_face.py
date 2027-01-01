"""Run with python3 -m unittest discover -s tests (requires uv)."""
import json
from pathlib import Path
import struct
import subprocess
import tempfile
import unittest

BUILD = Path(__file__).resolve().parents[1] / 'skills/lowpoly-face-glb/scripts/build_face.py'


class FaceTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.config = Path(tmp.name) / 'face.json'
        self.out = Path(tmp.name) / 'face.glb'

    def build(self, config):
        self.config.write_text(json.dumps(config))
        return subprocess.run(['uv', 'run', '--script', BUILD, self.config, self.out],
                              capture_output=True, text=True)

    def test_invalid_height(self):
        for height in (0, -1, float('nan'), float('inf'), True, '0.24'):
            with self.subTest(height=height):
                result = self.build({'head': {'height_m': height}})
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertIn('head.height_m', result.stderr)
                self.assertFalse(self.out.exists())

    def test_concave_patch_area(self):
        points = [[4, 1], [8, 2], [7, 3], [5, 4], [1, 4], [7, 2]]
        patch = {'type': 'patch', 'points': points, 'lift': 0.5}
        result = self.build({'head': {'height_m': 0.24}, 'eye': {'scale': 1},
                             'parts': [{'name': 'Test', 'color': '#112233', 'shapes': [patch]}]})
        self.assertEqual(result.returncode, 0, result.stderr)
        data = self.out.read_bytes()
        end = 20 + struct.unpack_from('<I', data, 12)[0]
        gltf = json.loads(data[20:end])
        mesh = next(m for m in gltf['meshes'] if m['name'] == 'Test')
        primitive = mesh['primitives'][0]

        def read(index, fmt):
            accessor = gltf['accessors'][index]
            view = gltf['bufferViews'][accessor['bufferView']]
            start = end + 8 + view['byteOffset']
            return list(struct.iter_unpack(fmt, data[start:start + view['byteLength']]))

        vertices = read(primitive['attributes']['POSITION'], '<fff')
        triangles = read(primitive['indices'], '<HHH')
        # Project onto XY and convert metres back to config units for both eyes.
        area = 0
        for i, j, k in triangles:
            (x, y, _), (u, v, _), (a, b, _) = vertices[i], vertices[j], vertices[k]
            area += abs((u-x)*(b-y) - (v-y)*(a-x)) / 2
        self.assertAlmostEqual(area / (0.24 / 100)**2, 2 * 6, places=4)
