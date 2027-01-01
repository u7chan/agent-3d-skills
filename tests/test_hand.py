"""Run with python3 -m unittest discover -s tests (requires uv)."""
import json
from pathlib import Path
import struct
import subprocess
import tempfile
import unittest

BUILD = Path(__file__).resolve().parents[1] / 'lowpoly-hand-glb/scripts/build_hand.py'


class HandTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.config = Path(tmp.name) / 'hand.json'
        self.out = Path(tmp.name) / 'hand.glb'

    def build(self, config):
        self.config.write_text(json.dumps(config))
        return subprocess.run(['uv', 'run', '--script', BUILD, self.config, self.out],
                              capture_output=True, text=True)

    def meshes(self, config):
        """Return {name: (vertices, triangles)} of a successful build."""
        result = self.build(config)
        self.assertEqual(result.returncode, 0, result.stderr)
        data = self.out.read_bytes()
        end = 20 + struct.unpack_from('<I', data, 12)[0]
        gltf = json.loads(data[20:end])

        def read(index, fmt):
            accessor = gltf['accessors'][index]
            view = gltf['bufferViews'][accessor['bufferView']]
            start = end + 8 + view['byteOffset']
            return list(struct.iter_unpack(fmt, data[start:start + view['byteLength']]))

        prims = {m['name']: m['primitives'][0] for m in gltf['meshes']}
        return {n: (read(p['attributes']['POSITION'], '<fff'), read(p['indices'], '<HHH'))
                for n, p in prims.items()}

    def test_invalid_config(self):
        cases = {
            'hand_length_m': {'hand_length_m': 0},
            'adjust.finger_width': {'adjust': {'finger_width': float('nan')}},
            'adjust.thumb_open': {'adjust': {'thumb_open': 90}},
            'subdiv': {'subdiv': True},
            'skin': {'skin': 'pink'},
            'adjust.finger_len': {'adjust': {'finger_len': 1.1}},
            'fingers.index の向き': {'fingers': {'index': {'tip': [84, 27.5, 1]}}},
            'fingers.index.base': {'fingers': {'index': {'base': [84, 27.5]}}},
            'fingers.ring.tip': {'fingers': {'ring': {'tip': [159, float('inf'), 0]}}},
            'thumb.rings[0] の向き': {'thumb': {'rings': [[[40, 43, -5], 12, 11, 72, 6]] * 3}},
            'palm[0]': {'palm': [[0, 0, 24]] * 6},
            '重なる': {'adjust': {'finger_width': 1.5}},
        }
        for message, config in cases.items():
            with self.subTest(message):
                result = self.build(config)
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertIn(message, result.stderr)
                self.assertFalse(self.out.exists())

    def test_t_pose_and_closed_surface(self):
        for level in (0, 1, 2):
            config = {'subdiv': level}
            with self.subTest(config):
                hands = self.meshes(config)
                left, right = hands['Hand_L'][0], hands['Hand_R'][0]
                self.assertEqual([(-x, y, z) for x, y, z in left], right)
                self.assertAlmostEqual(max(x for x, _, _ in left), 0.17, delta=0.002)
                thumb = max(left, key=lambda p: p[2])
                self.assertGreater(thumb[2], -min(p[2] for p in left))  # thumb faces +Z
                for vertices, triangles in hands.values():
                    edges = {e for a, b, c in triangles for e in ((a, b), (b, c), (c, a))}
                    self.assertEqual(len(edges), 3 * len(triangles))  # consistent winding
                    rim = {a for a, b in edges if (b, a) not in edges}
                    self.assertEqual(len(rim), 20 * 2**level)
                    self.assertTrue(all(abs(vertices[i][0]) < 1e-6 for i in rim))  # open only at wrist
                    volume = 0
                    for i, j, k in triangles:
                        (a, b, c), (d, e, f), (g, h, m) = vertices[i], vertices[j], vertices[k]
                        volume += (a*(e*m - f*h) - b*(d*m - f*g) + c*(d*h - e*g)) / 6
                    self.assertGreater(volume, 0)  # faces point outward (wrist cap lies on x=0)

    def test_adjust(self):
        reach = lambda config: max(x for x, _, _ in self.meshes(config)['Hand_L'][0])
        self.assertAlmostEqual(reach({'adjust': {'finger_length': 1.1}}) - reach({}), 0.0083, delta=0.0005)
        self.assertAlmostEqual(reach({'hand_length_m': 0.34}), 2 * reach({}), places=5)
