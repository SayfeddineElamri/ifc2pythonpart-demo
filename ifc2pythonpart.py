#!/usr/bin/env python3
"""
IFC2PythonPart — démo
=====================

Auteur : Sayfeddine EL AMRI — github.com/SayfeddineElamri

Convertit un objet d'une maquette IFC en *PythonPart* Allplan : un script
``.py`` qui reconstruit la géométrie via l'API Allplan, et une palette
``.pyp`` qui expose les cotes et les attributs IFC à l'utilisateur.

Objectif : supprimer la remodélisation manuelle quand un objet doit passer
d'une plateforme IFC (Revit, Tekla, ArchiCAD…) vers Allplan.

Ceci est une **démonstration du principe**, volontairement réduite à
l'essentiel et lisible d'un bout à l'autre. Voir la section « Limites » du
README pour ce qui la sépare d'un outil de production.

Usage
-----
    python ifc2pythonpart.py examples/sample_insert.ifc --list
    python ifc2pythonpart.py examples/sample_insert.ifc --all -o out
    python ifc2pythonpart.py examples/sample_insert.ifc -i 0 -o out --preview
"""

from __future__ import annotations

import argparse
import os
import re
import sys

import numpy as np

import ifcopenshell
import ifcopenshell.geom
import ifcopenshell.util.element

# Allplan raisonne en millimètres ; ifcopenshell renvoie des mètres.
M_TO_MM = 1000.0


# ---------------------------------------------------------------------------
# 1. Lecture de l'IFC
# ---------------------------------------------------------------------------

def load_products(ifc_path: str) -> tuple:
    """Ouvre l'IFC et retourne (modèle, liste des produits porteurs de géométrie)."""
    model = ifcopenshell.open(ifc_path)
    products = [p for p in model.by_type("IfcProduct")
                if getattr(p, "Representation", None)]
    return model, products


def tessellate(product) -> tuple:
    """Produit -> (sommets Nx3 en mm, triangles Mx3 d'indices)."""
    settings = ifcopenshell.geom.settings()
    shape = ifcopenshell.geom.create_shape(settings, product)
    verts = np.asarray(shape.geometry.verts, dtype=float).reshape(-1, 3) * M_TO_MM
    faces = np.asarray(shape.geometry.faces, dtype=int).reshape(-1, 3)
    return verts, faces


def read_metadata(product) -> dict:
    """Métadonnées utiles : identité IFC, matériau, jeux de propriétés."""
    psets = ifcopenshell.util.element.get_psets(product) or {}
    material = ""
    for values in psets.values():
        for key in ("Materiau", "Material", "Matiere"):
            if key in values:
                material = str(values[key])
                break
        if material:
            break
    return {
        "name": product.Name or product.is_a(),
        "description": product.Description or "",
        "ifc_class": product.is_a(),
        "guid": product.GlobalId,
        "tag": getattr(product, "Tag", "") or "",
        "material": material,
    }


# ---------------------------------------------------------------------------
# 2. Nettoyage du maillage et mesures
# ---------------------------------------------------------------------------

def weld(verts: np.ndarray, faces: np.ndarray, tol: float = 1e-4) -> tuple:
    """Fusionne les sommets confondus et supprime les triangles dégénérés.

    Les tesselleurs produisent souvent le même point plusieurs fois ; sans
    cette étape le script généré contient des faces en double.
    """
    keys = np.round(verts / tol).astype(np.int64)
    _, first, inverse = np.unique(keys, axis=0, return_index=True,
                                  return_inverse=True)
    inverse = np.asarray(inverse).ravel()   # numpy >= 2.0 renvoie une colonne
    welded = verts[np.sort(first)]
    remap = np.empty(len(first), dtype=int)
    remap[inverse[np.sort(first)]] = np.arange(len(first))
    new_faces = remap[inverse[faces]]
    keep = ((new_faces[:, 0] != new_faces[:, 1]) &
            (new_faces[:, 1] != new_faces[:, 2]) &
            (new_faces[:, 0] != new_faces[:, 2]))
    return welded, new_faces[keep]


def measure(verts: np.ndarray, faces: np.ndarray) -> dict:
    """Encombrement, surface développée et volume (somme des tétraèdres signés)."""
    a, b, c = verts[faces[:, 0]], verts[faces[:, 1]], verts[faces[:, 2]]
    cross = np.cross(b - a, c - a)
    area = float(np.linalg.norm(cross, axis=1).sum() / 2.0)
    volume = float(abs(np.einsum("ij,ij->i", a, np.cross(b, c)).sum()) / 6.0)
    dims = (verts.max(axis=0) - verts.min(axis=0)) if len(verts) else np.zeros(3)
    return {"dims": tuple(float(d) for d in dims),
            "area_mm2": area, "volume_mm3": volume,
            "triangles": int(len(faces)), "vertices": int(len(verts))}


def recenter(verts: np.ndarray) -> tuple:
    """Ramène l'objet à l'origine ; le point d'insertion d'origine est conservé
    dans les attributs de la palette."""
    if not len(verts):
        return verts, (0.0, 0.0, 0.0)
    origin = verts.min(axis=0)
    return verts - origin, tuple(float(v) for v in origin)


# ---------------------------------------------------------------------------
# 3. Génération du script PythonPart (.py)
# ---------------------------------------------------------------------------

HEADER = '''"""PythonPart généré automatiquement depuis un IFC — ne pas éditer à la main."""

import NemAll_Python_Geometry as AllplanGeo
import NemAll_Python_BaseElements as AllplanBaseElements
import NemAll_Python_BasisElements as AllplanBasisElements

from PythonPart import View2D3D, PythonPart


def check_allplan_version(build_ele, version):
    return True


def create_element(build_ele, doc):
    return ImportedPart(doc).create(build_ele)


class ImportedPart:
    """Reconstruit le maillage importé face par face, puis l'emballe en PythonPart."""

    def __init__(self, doc):
        self.doc = doc
        self.elements = []

    def create(self, build_ele):
        scale = AllplanGeo.Matrix3D()
        scale.SetScaling(
            build_ele.dim_l.value / MODEL_SIZE[0],
            build_ele.dim_b.value / MODEL_SIZE[1],
            build_ele.dim_h.value / MODEL_SIZE[2],
        )
        props = AllplanBaseElements.CommonProperties()
        props.GetGlobalProperties()

        for polygon in MESH_FACES:
            edges = []
            for i in range(len(polygon)):
                p, q = polygon[i], polygon[(i + 1) % len(polygon)]
                edges.append(AllplanGeo.Line3D(AllplanGeo.Point3D(*p),
                                               AllplanGeo.Point3D(*q)))
            err, face = AllplanGeo.CreatePlanarBRep3D(edges)
            if face.IsValid():
                face = AllplanGeo.Transform(face, scale)
                self.elements.append(
                    AllplanBasisElements.ModelElement3D(props, face))

        part = PythonPart("ImportedPart",
                          parameter_list=build_ele.get_params_list(),
                          hash_value=build_ele.get_hash(),
                          python_file=build_ele.pyp_file_name,
                          views=[View2D3D(self.elements)])
        return (part.create(), [])
'''


def fmt(x: float) -> str:
    """Littéral compact au micron près — divise par ~2 le poids du script."""
    s = f"{float(x):.3f}".rstrip("0").rstrip(".")
    return s if s not in ("", "-0") else "0"


def generate_script(verts: np.ndarray, faces: np.ndarray, dims: tuple) -> str:
    rows = []
    for tri in faces:
        pts = ",".join("(%s,%s,%s)" % tuple(fmt(c) for c in verts[i]) for i in tri)
        rows.append(f"    [{pts}],")
    size = ", ".join(fmt(max(d, 1e-6)) for d in dims)
    return (HEADER
            + f"\n\nMODEL_SIZE = ({size})\n\nMESH_FACES = [\n"
            + "\n".join(rows) + "\n]\n")


# ---------------------------------------------------------------------------
# 4. Génération de la palette (.pyp)
# ---------------------------------------------------------------------------

def xml_escape(value) -> str:
    return (str(value).replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;"))


def generate_palette(script_name: str, meta: dict, metrics: dict,
                     origin: tuple, folder: str = "IFC2PP") -> str:
    def length(name, label, value):
        return (f"    <Parameter>\n      <Name>{name}</Name>\n"
                f"      <Text>{xml_escape(label)}</Text>\n"
                f"      <Value>{float(value):.3f}</Value>\n"
                f"      <ValueType>Length</ValueType>\n    </Parameter>")

    def text(name, value):
        return (f"    <Parameter>\n      <Enable>False</Enable>\n"
                f"      <Name>{name}</Name>\n      <Text>{name}</Text>\n"
                f"      <Value>{xml_escape(value)}</Value>\n"
                f"      <ValueType>String</ValueType>\n    </Parameter>")

    dims = metrics["dims"]
    geometry = [length("dim_l", "Longueur (X)", dims[0]),
                length("dim_b", "Largeur (Y)", dims[1]),
                length("dim_h", "Hauteur (Z)", dims[2])]
    attributes = [
        text("NOM", meta["name"]),
        text("DESIGNATION", meta["description"] or meta["ifc_class"]),
        text("IFC_CLASS", meta["ifc_class"]),
        text("IFC_GUID", meta["guid"]),
        text("REPERE", meta["tag"] or "-"),
        text("MATERIAU", meta["material"] or "-"),
        text("VOLUME_MM3", f"{metrics['volume_mm3']:.1f}"),
        text("SURFACE_MM2", f"{metrics['area_mm2']:.1f}"),
        text("INSERTION", "%.1f / %.1f / %.1f" % origin),
        text("SOURCE", "IFC2PythonPart (demo)"),
    ]
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n<Element>\n'
        f"  <Script>\n    <Name>{folder}\\{script_name}.py</Name>\n"
        f"    <Title>{xml_escape(meta['name'])}</Title>\n"
        "    <Version>1.0</Version>\n  </Script>\n"
        "  <Page>\n    <Name>Geometrie</Name>\n    <Text>Géométrie</Text>\n"
        + "\n".join(geometry)
        + "\n  </Page>\n"
        "  <Page>\n    <Name>Attributs</Name>\n    <Text>Attributs IFC</Text>\n"
        + "\n".join(attributes)
        + "\n  </Page>\n</Element>\n"
    )


# ---------------------------------------------------------------------------
# 5. Aperçu SVG (3 vues) — pour vérifier le résultat sans ouvrir Allplan
# ---------------------------------------------------------------------------

def write_preview(path: str, verts: np.ndarray, faces: np.ndarray, title: str):
    views = [("Face (XZ)", 0, 2), ("Côté (YZ)", 1, 2), ("Dessus (XY)", 0, 1)]
    pad, cell = 24, 240
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{3 * cell + 4 * pad}" '
             f'height="{cell + 3 * pad}" viewBox="0 0 {3 * cell + 4 * pad} {cell + 3 * pad}">',
             '<rect width="100%" height="100%" fill="#ffffff"/>',
             f'<text x="{pad}" y="{pad - 6}" font-family="sans-serif" '
             f'font-size="13" fill="#1f3864">{xml_escape(title)}</text>']
    for k, (label, ax, ay) in enumerate(views):
        pts = verts[:, [ax, ay]]
        lo, hi = pts.min(axis=0), pts.max(axis=0)
        span = max(float((hi - lo).max()), 1e-6)
        scale = (cell - 30) / span
        ox = pad + k * (cell + pad)
        oy = pad + 12
        # centrage de la vue dans sa case (échelle commune aux 3 vues)
        cx = (cell - (hi[0] - lo[0]) * scale) / 2.0
        cy = (cell - (hi[1] - lo[1]) * scale) / 2.0

        def project(p):
            x = ox + cx + (p[ax] - lo[0]) * scale
            y = oy + cell - cy - (p[ay] - lo[1]) * scale
            return f"{x:.1f},{y:.1f}"

        parts.append(f'<rect x="{ox}" y="{oy}" width="{cell}" height="{cell}" '
                     f'fill="#fafafa" stroke="#dddddd"/>')
        for tri in faces:
            poly = " ".join(project(verts[i]) for i in tri)
            parts.append(f'<polygon points="{poly}" fill="#1f3864" '
                         f'fill-opacity="0.07" stroke="#1f3864" stroke-width="0.4"/>')
        parts.append(f'<text x="{ox + 6}" y="{oy + cell + 16}" font-family="sans-serif" '
                     f'font-size="11" fill="#666666">{label}</text>')
    parts.append("</svg>")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(parts))


# ---------------------------------------------------------------------------
# 6. Orchestration
# ---------------------------------------------------------------------------

def safe_name(name: str) -> str:
    slug = re.sub(r"[^A-Za-z0-9_]+", "_", name).strip("_")
    return (slug or "part")[:40]


def convert(product, out_dir: str, preview: bool = False) -> dict:
    verts, faces = tessellate(product)
    verts, faces = weld(verts, faces)
    verts, origin = recenter(verts)
    metrics = measure(verts, faces)
    meta = read_metadata(product)

    os.makedirs(out_dir, exist_ok=True)
    base = safe_name(meta["name"])
    script_path = os.path.join(out_dir, base + ".py")
    palette_path = os.path.join(out_dir, base + ".pyp")

    with open(script_path, "w", encoding="utf-8") as fh:
        fh.write(generate_script(verts, faces, metrics["dims"]))
    with open(palette_path, "w", encoding="utf-8") as fh:
        fh.write(generate_palette(base, meta, metrics, origin))
    if preview:
        write_preview(os.path.join(out_dir, base + ".svg"), verts, faces,
                      meta["name"])

    return {"meta": meta, "metrics": metrics,
            "files": [script_path, palette_path]}


def main() -> int:
    ap = argparse.ArgumentParser(description="IFC -> PythonPart Allplan (démo)")
    ap.add_argument("ifc", help="fichier IFC source")
    ap.add_argument("-o", "--out", default="out", help="dossier de sortie")
    ap.add_argument("-i", "--index", type=int, help="index de l'objet à convertir")
    ap.add_argument("--all", action="store_true", help="convertir tous les objets")
    ap.add_argument("--list", action="store_true", help="lister les objets et sortir")
    ap.add_argument("--preview", action="store_true", help="écrire un aperçu SVG 3 vues")
    args = ap.parse_args()

    _, products = load_products(args.ifc)
    if not products:
        print("Aucun objet porteur de géométrie dans cet IFC.", file=sys.stderr)
        return 1

    if args.list or (args.index is None and not args.all):
        print(f"{len(products)} objet(s) dans {args.ifc} :")
        for i, p in enumerate(products):
            print(f"  [{i}] {p.is_a():<24} {p.Name or '(sans nom)'}")
        if args.list:
            return 0
        print("\nRelancer avec -i <index> ou --all.")
        return 0

    targets = products if args.all else [products[args.index]]
    for product in targets:
        result = convert(product, args.out, preview=args.preview)
        m, k = result["meta"], result["metrics"]
        print(f"{m['name']}  [{m['ifc_class']}]")
        print(f"  encombrement : {k['dims'][0]:.1f} x {k['dims'][1]:.1f} "
              f"x {k['dims'][2]:.1f} mm")
        print(f"  volume       : {k['volume_mm3'] / 1000:.1f} cm3   "
              f"surface : {k['area_mm2'] / 100:.1f} cm2")
        print(f"  maillage     : {k['vertices']} sommets / {k['triangles']} triangles")
        for path in result["files"]:
            print(f"  -> {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
