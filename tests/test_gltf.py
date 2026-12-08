import base64
import json
import unittest
from pathlib import Path

MODEL = Path(__file__).parents[1] / "app/static/models/gemelo_recogida_agua.gltf"


class GltfTests(unittest.TestCase):
    def test_model_is_embedded_gltf_2_with_identified_components(self) -> None:
        document = json.loads(MODEL.read_text(encoding="utf-8"))
        self.assertEqual(document["asset"]["version"], "2.0")
        names = {node["name"] for node in document["nodes"]}
        self.assertIn("BLD-001_Building", names)
        self.assertIn("RF-001_RoofLeft", names)
        self.assertIn("DR-001_Door", names)
        self.assertIn("TK-001_Tank", names)
        self.assertIn("WATER-001_Level", names)
        self.assertIn("PU-001_Pump", names)
        self.assertIn("MAINS-001_SupplyPipe", names)
        self.assertEqual(document["asset"]["extras"]["configuration"], "as-built")

    def test_model_contains_visual_detail_and_texture_coordinates(self) -> None:
        document = json.loads(MODEL.read_text(encoding="utf-8"))
        names = {node["name"] for node in document["nodes"]}
        self.assertGreater(len(names), 50)
        self.assertIn("CH-001_Chimney", names)
        self.assertIn("TK-001_Lid", names)
        self.assertIn("PU-001_Motor", names)
        for mesh in document["meshes"]:
            self.assertIn("TEXCOORD_0", mesh["primitives"][0]["attributes"])

    def test_cylinder_faces_point_outward(self) -> None:
        from tools.generate_gltf import cylinder_geometry

        positions, normals, _, indices = cylinder_geometry(8)
        for offset in range(0, len(indices), 3):
            i, j, k = (3 * index for index in indices[offset:offset + 3])
            a = [positions[j+d] - positions[i+d] for d in range(3)]
            b = [positions[k+d] - positions[i+d] for d in range(3)]
            cross = [a[1]*b[2] - a[2]*b[1], a[2]*b[0] - a[0]*b[2], a[0]*b[1] - a[1]*b[0]]
            self.assertGreater(sum(cross[d] * normals[i+d] for d in range(3)), 0)

    def test_embedded_buffer_matches_declared_length(self) -> None:
        document = json.loads(MODEL.read_text(encoding="utf-8"))
        buffer = document["buffers"][0]
        encoded = buffer["uri"].split(",", 1)[1]
        self.assertEqual(len(base64.b64decode(encoded)), buffer["byteLength"])

    def test_dynamic_components_are_linked_to_tags(self) -> None:
        document = json.loads(MODEL.read_text(encoding="utf-8"))
        nodes = {node["name"]: node for node in document["nodes"]}
        self.assertEqual(nodes["WATER-001_Level"]["extras"]["tag"], "TANK.level")
        self.assertEqual(nodes["PU-001_Pump"]["extras"]["tag"], "PUMP.status.on")
        self.assertEqual(nodes["MAINS-001_SupplyPipe"]["extras"]["tag"], "MAINS.flow")
