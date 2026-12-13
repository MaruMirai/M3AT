"""Read a VRM (binary glTF) without Blender: a mesh's positions, triangles per primitive (with
its material), UVs and morph targets (dev_notes/anime_faces.md, "VRoid")."""
import json, struct, numpy as np
CT = {5120: np.int8, 5121: np.uint8, 5122: np.int16, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}
NC = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}

class VRM:
    def __init__(self, path):
        b = open(path, "rb").read()
        clen, _ = struct.unpack("<I4s", b[12:20])
        self.J = json.loads(b[20:20 + clen])
        off = 20 + clen
        blen, _ = struct.unpack("<I4s", b[off:off + 8])
        self.bin = b[off + 8:off + 8 + blen]

    def acc(self, i):
        a = self.J["accessors"][i]; bv = self.J["bufferViews"][a["bufferView"]]
        dt = CT[a["componentType"]]; n = NC[a["type"]]
        start = bv.get("byteOffset", 0) + a.get("byteOffset", 0)
        stride = bv.get("byteStride", 0) or np.dtype(dt).itemsize * n
        raw = np.frombuffer(self.bin, np.uint8, count=stride * (a["count"] - 1) + np.dtype(dt).itemsize * n, offset=start)
        out = np.lib.stride_tricks.as_strided(raw, shape=(a["count"], np.dtype(dt).itemsize * n), strides=(stride, 1)).copy()
        return out.view(dt).reshape(a["count"], n) if n > 1 else out.view(dt).reshape(a["count"])

    def mesh(self, name_part):
        me = next(m for m in self.J["meshes"] if name_part in m["name"])
        prims = me["primitives"]
        pos = self.acc(prims[0]["attributes"]["POSITION"])
        uv = self.acc(prims[0]["attributes"]["TEXCOORD_0"]) if "TEXCOORD_0" in prims[0]["attributes"] else None
        tris = {}
        for p in prims:
            mat = self.J["materials"][p["material"]]["name"]
            tris[mat] = self.acc(p["indices"]).reshape(-1, 3)
        names = me.get("extras", {}).get("targetNames") or prims[0].get("extras", {}).get("targetNames") or []
        targets = {}
        for k, t in enumerate(prims[0].get("targets", [])):
            targets[names[k] if k < len(names) else f"t{k}"] = self.acc(t["POSITION"])
        return pos, tris, uv, targets
