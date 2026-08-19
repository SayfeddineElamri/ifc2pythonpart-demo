#!/usr/bin/env python3
"""
Contrôles de non-régression sur l'IFC de démonstration.

    python test_demo.py        (autonome)
    pytest test_demo.py        (si pytest est installé)
"""

import os
import tempfile

import numpy as np

import ifc2pythonpart as conv
from make_sample_ifc import build

SAMPLE = os.path.join(os.path.dirname(__file__), "examples", "sample_insert.ifc")


def sample_path():
    if not os.path.exists(SAMPLE):
        os.makedirs(os.path.dirname(SAMPLE), exist_ok=True)
        build(SAMPLE)
    return SAMPLE


def test_volume_de_la_platine():
    """240 x 180 x 15 mm : le volume calculé doit tomber au mm3 près."""
    _, products = conv.load_products(sample_path())
    plate = next(p for p in products if p.is_a() == "IfcPlate")
    verts, faces = conv.weld(*conv.tessellate(plate))
    metrics = conv.measure(verts, faces)
    assert abs(metrics["volume_mm3"] - 240 * 180 * 15) < 1.0
    assert np.allclose(metrics["dims"], (240, 180, 15), atol=1e-3)


def test_soudure_des_sommets():
    """Un pavé droit tessellé se réduit à 8 sommets une fois soudé."""
    _, products = conv.load_products(sample_path())
    plate = next(p for p in products if p.is_a() == "IfcPlate")
    verts, faces = conv.weld(*conv.tessellate(plate))
    assert len(verts) == 8
    assert len(faces) == 12          # 6 faces x 2 triangles
    assert faces.max() < len(verts)  # aucun indice orphelin


def test_recentrage_a_lorigine():
    _, products = conv.load_products(sample_path())
    verts, _ = conv.weld(*conv.tessellate(products[0]))
    moved, origin = conv.recenter(verts)
    assert np.allclose(moved.min(axis=0), 0.0, atol=1e-6)
    assert not np.allclose(origin, 0.0)   # la platine est centrée en XY dans l'IFC


def test_fichiers_generes():
    """Le .py doit être du Python valide, le .pyp du XML valide."""
    import ast
    import xml.dom.minidom

    _, products = conv.load_products(sample_path())
    with tempfile.TemporaryDirectory() as tmp:
        result = conv.convert(products[0], tmp)
        script, palette = result["files"]
        ast.parse(open(script, encoding="utf-8").read())
        xml.dom.minidom.parse(palette)
        assert "MESH_FACES" in open(script, encoding="utf-8").read()
        assert "IFC_GUID" in open(palette, encoding="utf-8").read()


if __name__ == "__main__":
    checks = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    for check in checks:
        check()
        print(f"OK  {check.__name__}")
    print(f"\n{len(checks)} controles passes.")
