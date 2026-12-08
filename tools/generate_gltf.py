from __future__ import annotations

import base64
import json
import math
import struct
from pathlib import Path

OUTPUT = Path(__file__).parents[1] / "app/static/models/gemelo_recogida_agua.gltf"


def cube_geometry() -> tuple[list[float], list[float], list[float], list[int]]:
    faces = [
        ((0, 0, 1), [(-1, -1, 1), (1, -1, 1), (1, 1, 1), (-1, 1, 1)]),
        ((0, 0, -1), [(1, -1, -1), (-1, -1, -1), (-1, 1, -1), (1, 1, -1)]),
        ((1, 0, 0), [(1, -1, 1), (1, -1, -1), (1, 1, -1), (1, 1, 1)]),
        ((-1, 0, 0), [(-1, -1, -1), (-1, -1, 1), (-1, 1, 1), (-1, 1, -1)]),
        ((0, 1, 0), [(-1, 1, 1), (1, 1, 1), (1, 1, -1), (-1, 1, -1)]),
        ((0, -1, 0), [(-1, -1, -1), (1, -1, -1), (1, -1, 1), (-1, -1, 1)]),
    ]
    positions: list[float] = []
    normals: list[float] = []
    uvs: list[float] = []
    indices: list[int] = []
    for normal, vertices in faces:
        start = len(positions) // 3
        for vertex, uv in zip(vertices, [(0, 0), (1, 0), (1, 1), (0, 1)]):
            positions.extend(vertex)
            normals.extend(normal)
            uvs.extend(uv)
        indices.extend([start, start + 1, start + 2, start, start + 2, start + 3])
    return positions, normals, uvs, indices


def cylinder_geometry(segments: int = 32) -> tuple[list[float], list[float], list[float], list[int]]:
    positions: list[float] = []
    normals: list[float] = []
    uvs: list[float] = []
    indices: list[int] = []
    for index in range(segments + 1):
        angle = index * 2 * math.pi / segments
        x, z = math.cos(angle), math.sin(angle)
        positions.extend([x, -1, z, x, 1, z])
        normals.extend([x, 0, z, x, 0, z])
        uvs.extend([index / segments, 0, index / segments, 1])
    for index in range(segments):
        next_index = index + 1
        bottom = index * 2
        top = bottom + 1
        next_bottom = next_index * 2
        next_top = next_bottom + 1
        indices.extend([bottom, top, next_bottom, top, next_top, next_bottom])
    for y, normal_y, reverse in [(-1, -1, True), (1, 1, False)]:
        center = len(positions) // 3
        positions.extend([0, y, 0])
        normals.extend([0, normal_y, 0])
        uvs.extend([0.5, 0.5])
        ring: list[int] = []
        for index in range(segments):
            angle = index * 2 * math.pi / segments
            ring.append(len(positions) // 3)
            positions.extend([math.cos(angle), y, math.sin(angle)])
            normals.extend([0, normal_y, 0])
            uvs.extend([(math.cos(angle) + 1) / 2, (math.sin(angle) + 1) / 2])
        for index in range(segments):
            a, b = ring[index], ring[(index + 1) % segments]
            indices.extend([center, a, b] if reverse else [center, b, a])
    return positions, normals, uvs, indices


def revolved_profile(profile, segments=32):
    """Revolve (radius, height) pairs, leaving the centre hollow."""
    positions, normals, uvs, indices = [], [], [], []
    for row, ((r0, y0), (r1, y1)) in enumerate(zip(profile, profile[1:])):
        dr, dy = r1 - r0, y1 - y0
        length = math.hypot(dr, dy)
        for i in range(segments + 1):
            angle = math.tau * i / segments
            x, z = math.cos(angle), math.sin(angle)
            start = len(positions) // 3
            for j, (radius, height) in enumerate(((r0, y0), (r1, y1))):
                positions.extend((radius * x, height, radius * z))
                normals.extend((dy * x / length, -dr / length, dy * z / length))
                uvs.extend((i / segments, (row + j) / (len(profile) - 1)))
            if i < segments:
                indices.extend((start, start+1, start+2, start+1, start+3, start+2))
    return positions, normals, uvs, indices


def build() -> dict[str, object]:
    binary = bytearray()
    buffer_views: list[dict[str, int]] = []
    accessors: list[dict[str, object]] = []

    def align() -> None:
        while len(binary) % 4:
            binary.append(0)

    def add_geometry(positions: list[float], normals: list[float], uvs: list[float], indices: list[int]) -> tuple[int, int, int, int]:
        align()
        position_offset = len(binary)
        binary.extend(struct.pack(f"<{len(positions)}f", *positions))
        position_view = len(buffer_views)
        buffer_views.append({"buffer": 0, "byteOffset": position_offset, "byteLength": len(positions) * 4, "target": 34962})
        position_accessor = len(accessors)
        xs, ys, zs = positions[0::3], positions[1::3], positions[2::3]
        accessors.append({"bufferView": position_view, "componentType": 5126, "count": len(positions) // 3, "type": "VEC3", "min": [min(xs), min(ys), min(zs)], "max": [max(xs), max(ys), max(zs)]})

        align()
        normal_offset = len(binary)
        binary.extend(struct.pack(f"<{len(normals)}f", *normals))
        normal_view = len(buffer_views)
        buffer_views.append({"buffer": 0, "byteOffset": normal_offset, "byteLength": len(normals) * 4, "target": 34962})
        normal_accessor = len(accessors)
        accessors.append({"bufferView": normal_view, "componentType": 5126, "count": len(normals) // 3, "type": "VEC3"})

        align()
        uv_offset = len(binary)
        binary.extend(struct.pack(f"<{len(uvs)}f", *uvs))
        uv_view = len(buffer_views)
        buffer_views.append({"buffer": 0, "byteOffset": uv_offset, "byteLength": len(uvs) * 4, "target": 34962})
        uv_accessor = len(accessors)
        accessors.append({"bufferView": uv_view, "componentType": 5126, "count": len(uvs) // 2, "type": "VEC2", "min": [0, 0], "max": [1, 1]})

        align()
        index_offset = len(binary)
        binary.extend(struct.pack(f"<{len(indices)}H", *indices))
        index_view = len(buffer_views)
        buffer_views.append({"buffer": 0, "byteOffset": index_offset, "byteLength": len(indices) * 2, "target": 34963})
        index_accessor = len(accessors)
        accessors.append({"bufferView": index_view, "componentType": 5123, "count": len(indices), "type": "SCALAR", "min": [min(indices)], "max": [max(indices)]})
        return position_accessor, normal_accessor, uv_accessor, index_accessor

    cube = add_geometry(*cube_geometry())
    cylinder = add_geometry(*cylinder_geometry())

    tank = add_geometry(*revolved_profile([(0.88, -1), (0.98, -0.94), (1, -0.86), (1, 0.83), (0.98, 0.9), (0.86, 0.96), (0.42, 1)]))
    band = add_geometry(*revolved_profile([(0.97, -1), (1, -0.55), (1, 0.55), (0.97, 1)]))
    crown = add_geometry(*revolved_profile([(0.04, -1), (0.68, -0.75), (1, -0.16), (0.84, 0.45), (0.49, 0.8), (0.03, 1)], 12))

    materials = [
        {"name": "Concrete", "pbrMetallicRoughness": {"baseColorFactor": [0.42, 0.48, 0.5, 1], "metallicFactor": 0, "roughnessFactor": 0.9}},
        {"name": "TankShell", "pbrMetallicRoughness": {"baseColorFactor": [0.55, 0.7, 0.76, 0.28], "metallicFactor": 0.1, "roughnessFactor": 0.25}, "alphaMode": "BLEND", "doubleSided": True},
        {"name": "Water", "pbrMetallicRoughness": {"baseColorFactor": [0.03, 0.48, 0.75, 0.82], "metallicFactor": 0, "roughnessFactor": 0.18}, "alphaMode": "BLEND"},
        {"name": "Pipe", "pbrMetallicRoughness": {"baseColorFactor": [0.18, 0.25, 0.29, 1], "metallicFactor": 0.65, "roughnessFactor": 0.3}},
        {"name": "Pump", "pbrMetallicRoughness": {"baseColorFactor": [0.95, 0.48, 0.08, 1], "metallicFactor": 0.25, "roughnessFactor": 0.4}},
        {"name": "Sensor", "pbrMetallicRoughness": {"baseColorFactor": [0.15, 0.78, 0.55, 1], "metallicFactor": 0.1, "roughnessFactor": 0.35}},
        {"name": "Roof", "pbrMetallicRoughness": {"baseColorFactor": [0.48, 0.18, 0.14, 1], "metallicFactor": 0, "roughnessFactor": 0.8}},
        {"name": "Wall", "pbrMetallicRoughness": {"baseColorFactor": [0.82, 0.75, 0.61, 1], "metallicFactor": 0, "roughnessFactor": 0.9}},
        {"name": "Window", "pbrMetallicRoughness": {"baseColorFactor": [0.08, 0.38, 0.58, 1], "metallicFactor": 0.2, "roughnessFactor": 0.18}},
        {"name": "Grass", "pbrMetallicRoughness": {"baseColorFactor": [0.15, 0.34, 0.12, 1], "metallicFactor": 0, "roughnessFactor": 1}},
        {"name": "Wood", "pbrMetallicRoughness": {"baseColorFactor": [0.28, 0.12, 0.055, 1], "metallicFactor": 0, "roughnessFactor": 0.72}},
        {"name": "Foundation", "pbrMetallicRoughness": {"baseColorFactor": [0.32, 0.34, 0.35, 1], "metallicFactor": 0, "roughnessFactor": 0.95}},
        {"name": "Paving", "pbrMetallicRoughness": {"baseColorFactor": [0.43, 0.44, 0.42, 1], "metallicFactor": 0, "roughnessFactor": 0.88}},
        {"name": "MetalDark", "pbrMetallicRoughness": {"baseColorFactor": [0.08, 0.1, 0.11, 1], "metallicFactor": 0.82, "roughnessFactor": 0.25}},
        {"name": "Foliage", "pbrMetallicRoughness": {"baseColorFactor": [0.08, 0.28, 0.08, 1], "metallicFactor": 0, "roughnessFactor": 0.95}},
        {"name": "MainsPipe", "pbrMetallicRoughness": {"baseColorFactor": [0.08, 0.42, 0.82, 1], "metallicFactor": 0.2, "roughnessFactor": 0.35}},
    ]

    meshes = []
    for name, geometry, material in [
        ("CubeConcrete", cube, 0), ("CylinderTank", tank, 1), ("CylinderWater", cylinder, 2),
        ("CylinderPipe", cylinder, 3), ("CubePump", cube, 4), ("CubeSensor", cube, 5), ("CubeRoof", cube, 6),
        ("CubeWall", cube, 7), ("CubeWindow", cube, 8), ("CubeGrass", cube, 9),
        ("CubeWood", cube, 10), ("CubeFoundation", cube, 11), ("CubePaving", cube, 12),
        ("CubeMetalDark", cube, 13), ("CubeFoliage", cube, 14), ("CylinderPump", cylinder, 4),
        ("CylinderMetalDark", cylinder, 13), ("CrownFoliage", crown, 14), ("TankBand", band, 3),
        ("CylinderMainsPipe", cylinder, 15),
    ]:
        position, normal, uv, index = geometry
        meshes.append({"name": name, "primitives": [{"attributes": {"POSITION": position, "NORMAL": normal, "TEXCOORD_0": uv}, "indices": index, "material": material}]})

    nodes = [
        {"name": "GRA-001_GemeloRecogidaAgua", "children": [], "extras": {"id": "GRA-001", "type": "asset", "configuration": "as-built v1.1"}},
        {"name": "SITE-001_Grass", "mesh": 9, "translation": [0, -0.22, 0], "scale": [6.2, 0.08, 4.2], "extras": {"id": "SITE-001"}},
        {"name": "BLD-001_Building", "mesh": 7, "translation": [-2.7, 1.65, 0], "scale": [2.25, 1.65, 2.2], "extras": {"id": "BLD-001", "type": "building"}},
        {"name": "RF-001_RoofLeft", "mesh": 6, "translation": [-3.72, 3.55, 0], "rotation": [0, 0, 0.2133, 0.9770], "scale": [1.35, 0.12, 2.45], "extras": {"id": "RF-001-L", "area_m2": 60, "tag": "WEATHER.rainfall"}},
        {"name": "RF-002_RoofRight", "mesh": 6, "translation": [-1.68, 3.55, 0], "rotation": [0, 0, -0.2133, 0.9770], "scale": [1.35, 0.12, 2.45], "extras": {"id": "RF-001-R", "area_m2": 60, "tag": "WEATHER.rainfall"}},
        {"name": "DR-001_Door", "mesh": 4, "translation": [-2.7, 0.85, 2.22], "scale": [0.48, 0.85, 0.06], "extras": {"id": "DR-001"}},
        {"name": "WN-001_Window", "mesh": 8, "translation": [-4.05, 1.85, 2.22], "scale": [0.55, 0.55, 0.06], "extras": {"id": "WN-001"}},
        {"name": "WN-002_Window", "mesh": 8, "translation": [-1.35, 1.85, 2.22], "scale": [0.55, 0.55, 0.06], "extras": {"id": "WN-002"}},
        {"name": "GT-001_Gutter", "mesh": 3, "translation": [-0.48, 3.12, 0], "rotation": [0.7071, 0, 0, 0.7071], "scale": [0.1, 2.35, 0.1], "extras": {"id": "GT-001", "tag": "TANK.inflow"}},
        {"name": "DP-001_Downpipe", "mesh": 3, "translation": [-0.48, 1.65, 1.95], "scale": [0.1, 1.45, 0.1], "extras": {"id": "DP-001", "tag": "TANK.inflow"}},
        {"name": "IN-001_InletPipe", "mesh": 3, "translation": [0.65, 0.32, 1.95], "rotation": [0, 0, 0.7071, 0.7071], "scale": [0.1, 1.12, 0.1], "extras": {"id": "IN-001", "tag": "TANK.inflow"}},
        {"name": "TK-001_Tank", "mesh": 1, "translation": [2.25, 1.45, 0.65], "scale": [1.25, 1.45, 1.25], "extras": {"id": "TK-001", "capacity_l": 5000, "tags": ["TANK.level"]}},
        {"name": "WATER-001_Level", "mesh": 2, "translation": [2.25, 0.75, 0.65], "scale": [1.13, 0.7, 1.13], "extras": {"id": "WATER-001", "tag": "TANK.level", "dynamic": True}},
        {"name": "LS-001_LevelSensor", "mesh": 5, "translation": [2.25, 3.08, 0.65], "scale": [0.18, 0.12, 0.18], "extras": {"id": "LS-001", "tag": "TANK.level", "serial": "SIM-LS-001", "firmware": "sim-1.0", "calibration": "2026-12-02"}},
        {"name": "FS-001_FlowSensor", "mesh": 5, "translation": [1.3, 0.32, 1.95], "scale": [0.16, 0.2, 0.16], "extras": {"id": "FS-001", "tag": "TANK.inflow", "serial": "SIM-FS-001", "firmware": "sim-1.0", "calibration": "2026-12-02"}},
        {"name": "PU-001_Pump", "mesh": 15, "translation": [3.85, 0.5, 0.65], "rotation": [0, 0, 0.7071, 0.7071], "scale": [0.4, 0.55, 0.4], "extras": {"id": "PU-001", "tag": "PUMP.status.on", "dynamic": True, "serial": "SIM-PU-001", "firmware": "sim-1.0", "nominal_flow_l_min": 18}},
        {"name": "VA-001_Valve", "mesh": 5, "translation": [4.55, 0.5, 0.65], "scale": [0.2, 0.26, 0.26], "extras": {"id": "VA-001", "tag": "PUMP.command.duration"}},
        {"name": "OUT-001_OutletPipe", "mesh": 3, "translation": [5.25, 0.5, 0.65], "rotation": [0, 0, 0.7071, 0.7071], "scale": [0.1, 0.7, 0.1], "extras": {"id": "OUT-001", "tag": "TANK.outflow"}},
        {"name": "MAINS-001_SupplyPipe", "mesh": 19, "translation": [2.1, 0.27, -1.7], "rotation": [0, 0, 0.7071, 0.7071], "scale": [0.075, 2.4, 0.075], "extras": {"id": "MAINS-001", "tag": "MAINS.flow"}},
        {"name": "MAINS-001_Connector", "mesh": 19, "translation": [4.5, 0.27, -0.52], "rotation": [0.7071, 0, 0, 0.7071], "scale": [0.075, 1.18, 0.075], "extras": {"id": "MAINS-001-C", "tag": "MAINS.flow"}},
        {"name": "MV-001_MainsValve", "mesh": 5, "translation": [4.5, 0.27, -1.0], "scale": [0.16, 0.22, 0.22], "extras": {"id": "MV-001", "tag": "MAINS.valve.on"}},
    ]

    detail_nodes = [
        {"name": "BLD-001_Foundation", "mesh": 11, "translation": [-2.7, 0.08, 0], "scale": [2.42, 0.22, 2.36]},
        {"name": "BLD-001_EaveFront", "mesh": 10, "translation": [-2.7, 3.1, 2.3], "scale": [2.5, 0.09, 0.1]},
        {"name": "BLD-001_EaveBack", "mesh": 10, "translation": [-2.7, 3.1, -2.3], "scale": [2.5, 0.09, 0.1]},
        {"name": "BLD-001_Ridge", "mesh": 13, "translation": [-2.7, 4.12, 0], "rotation": [0.7071, 0, 0, 0.7071], "scale": [0.08, 2.5, 0.08]},
        {"name": "CH-001_Chimney", "mesh": 7, "translation": [-3.8, 4.0, -0.8], "scale": [0.28, 0.72, 0.3]},
        {"name": "CH-001_Cap", "mesh": 13, "translation": [-3.8, 4.75, -0.8], "scale": [0.38, 0.06, 0.4]},
        {"name": "DR-001_FrameTop", "mesh": 10, "translation": [-2.7, 1.73, 2.29], "scale": [0.58, 0.07, 0.07]},
        {"name": "DR-001_FrameLeft", "mesh": 10, "translation": [-3.23, 0.86, 2.29], "scale": [0.06, 0.88, 0.07]},
        {"name": "DR-001_FrameRight", "mesh": 10, "translation": [-2.17, 0.86, 2.29], "scale": [0.06, 0.88, 0.07]},
        {"name": "DR-001_Handle", "mesh": 13, "translation": [-2.3, 0.9, 2.36], "scale": [0.035, 0.035, 0.035]},
        {"name": "BLD-001_Step", "mesh": 12, "translation": [-2.7, 0.18, 2.65], "scale": [0.72, 0.18, 0.38]},
        {"name": "TK-001_Base", "mesh": 11, "translation": [2.25, 0.03, 0.65], "scale": [1.48, 0.14, 1.48]},
        {"name": "TK-001_Lid", "mesh": 16, "translation": [2.25, 3.0, 0.65], "scale": [0.55, 0.12, 0.55]},
        {"name": "TK-001_Vent", "mesh": 3, "translation": [2.25, 3.25, 0.65], "scale": [0.12, 0.18, 0.12]},
        {"name": "PU-001_Base", "mesh": 11, "translation": [3.85, 0.12, 0.65], "scale": [0.65, 0.12, 0.62]},
        {"name": "PU-001_Motor", "mesh": 13, "translation": [3.85, 0.88, 0.65], "rotation": [0, 0, 0.7071, 0.7071], "scale": [0.3, 0.38, 0.3]},
        {"name": "VA-001_Handle", "mesh": 4, "translation": [4.55, 0.84, 0.65], "scale": [0.33, 0.04, 0.08]},
    ]

    for index, x in enumerate([-4.05, -1.35], start=1):
        detail_nodes.extend([
            {"name": f"WN-00{index}_FrameTop", "mesh": 10, "translation": [x, 2.43, 2.29], "scale": [0.64, 0.055, 0.06]},
            {"name": f"WN-00{index}_FrameBottom", "mesh": 10, "translation": [x, 1.27, 2.29], "scale": [0.64, 0.055, 0.06]},
            {"name": f"WN-00{index}_FrameLeft", "mesh": 10, "translation": [x - 0.59, 1.85, 2.29], "scale": [0.055, 0.58, 0.06]},
            {"name": f"WN-00{index}_FrameRight", "mesh": 10, "translation": [x + 0.59, 1.85, 2.29], "scale": [0.055, 0.58, 0.06]},
            {"name": f"WN-00{index}_Mullion", "mesh": 10, "translation": [x, 1.85, 2.31], "scale": [0.035, 0.55, 0.05]},
        ])

    for index, x in enumerate([-4.6, -3.65, -2.7, -1.75, -0.8]):
        detail_nodes.append({"name": f"PV-{index:03d}_Paving", "mesh": 12, "translation": [x, -0.08, 3.0], "scale": [0.38, 0.05, 0.34]})

    for index, y in enumerate([0.32, 0.78, 1.24, 1.7, 2.16, 2.62]):
        detail_nodes.append({"name": f"TK-001_Rib-{index:02d}", "mesh": 18, "translation": [2.25, y, 0.65], "scale": [1.285, 0.025, 1.285]})

    for index, (x, z, scale) in enumerate([(-5.3, -2.9, 0.62), (-4.5, -3.2, 0.5), (-0.3, -3.0, 0.68), (0.4, -2.65, 0.48)]):
        detail_nodes.extend([
            {"name": f"TREE-{index:03d}_Trunk", "mesh": 10, "translation": [x, 0.45, z], "scale": [0.11, 0.5, 0.11]},
            {"name": f"TREE-{index:03d}_Crown", "mesh": 17, "translation": [x, 1.15, z], "scale": [scale, scale * 0.9, scale]},
        ])

    detail_nodes.append({"name": "IN-001_TankCoupling", "mesh": 3, "translation": [1.76, 0.32, 1.75], "rotation": [0.7071, 0, 0, 0.7071], "scale": [0.12, 0.28, 0.12]})
    nodes.extend(detail_nodes)
    nodes[0]["children"] = list(range(1, len(nodes)))

    encoded = base64.b64encode(binary).decode("ascii")
    return {
        "asset": {"version": "2.0", "generator": "Generador glTF Gemelo Recogida Agua", "extras": {"project": "Gemelo Recogida Agua", "configuration": "as-built", "version": "1.0", "generated": "2026-12-02"}},
        "scene": 0,
        "scenes": [{"name": "GemeloRecogidaAgua", "nodes": [0]}],
        "nodes": nodes,
        "meshes": meshes,
        "materials": materials,
        "accessors": accessors,
        "bufferViews": buffer_views,
        "buffers": [{"byteLength": len(binary), "uri": f"data:application/octet-stream;base64,{encoded}"}],
    }


def main() -> None:
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(build(), separators=(",", ":")), encoding="utf-8")
    print(OUTPUT)


if __name__ == "__main__":
    main()
