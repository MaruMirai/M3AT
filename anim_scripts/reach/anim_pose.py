"""Blender: walk.py poses (rest -> posed bone transforms, armature space) read from an exported anim.txt."""
import numpy as np
from mathutils import Matrix, Vector, Quaternion
import walk
import survey

P = Matrix(((-1, 0, 0), (0, 0, -1), (0, 1, 0)))   # anim.txt's x right, y up, z forward -> Blender's

class Clips:
    def __init__(self, path=survey.DEFAULT):
        self.bones, self.heads, self.clips = survey.load(path)
        self.size = (walk.head['upper_arm.L'] - walk.head['spine']).length / np.linalg.norm(
            self.heads['upper_arm.L'] - self.heads['spine'])

    def pose(self, clip, f):
        F = self.clips[clip][f]
        X = {}
        for i, b in enumerate(self.bones):
            if b not in walk.head:
                continue
            R = P @ Quaternion(F[i, :4]).to_matrix() @ P.transposed()
            X[b] = Matrix.Translation(P @ Vector(F[i, 4:7]) * self.size) @ R.to_4x4() @ Matrix.Translation(-walk.head[b])
        return X
