"""Recompute every vector file and compare with ../vectors. Exit 1 on any difference."""
import os
import sys

from gen_vectors import OUT, build, dump

bad = 0
for name, obj in build().items():
    path = os.path.join(OUT, name)
    with open(path, encoding="utf-8") as f:
        if f.read() != dump(obj):
            bad += 1
            print("DIFFERS", name)
        else:
            print("ok", name)
sys.exit(1 if bad else 0)
