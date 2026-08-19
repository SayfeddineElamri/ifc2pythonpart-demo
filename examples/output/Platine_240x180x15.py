"""PythonPart généré automatiquement depuis un IFC — ne pas éditer à la main."""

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


MODEL_SIZE = (240, 180, 15)

MESH_FACES = [
    [(0,0,15),(0,0,0),(240,0,0)],
    [(240,0,15),(0,0,15),(240,0,0)],
    [(240,0,15),(240,0,0),(240,180,0)],
    [(240,180,15),(240,0,15),(240,180,0)],
    [(240,180,15),(240,180,0),(0,180,0)],
    [(0,180,15),(240,180,15),(0,180,0)],
    [(0,180,15),(0,180,0),(0,0,0)],
    [(0,0,15),(0,180,15),(0,0,0)],
    [(240,0,0),(0,0,0),(240,180,0)],
    [(0,0,0),(0,180,0),(240,180,0)],
    [(240,180,15),(0,0,15),(240,0,15)],
    [(240,180,15),(0,180,15),(0,0,15)],
]
