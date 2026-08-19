#!/usr/bin/env python3
"""
Génère un fichier IFC4 de démonstration : une platine d'ancrage percée
surmontée d'un goujon.

Géométrie entièrement inventée pour la démo. Aucune donnée de projet réel.

    python make_sample_ifc.py examples/sample_insert.ifc
"""

import sys
import uuid

import ifcopenshell


def guid():
    return ifcopenshell.guid.compress(uuid.uuid4().hex)


def build(path):
    f = ifcopenshell.file(schema="IFC4")

    # --- unités : millimètres -------------------------------------------------
    mm = f.create_entity("IfcSIUnit", UnitType="LENGTHUNIT",
                         Prefix="MILLI", Name="METRE")
    m2 = f.create_entity("IfcSIUnit", UnitType="AREAUNIT", Name="SQUARE_METRE")
    m3 = f.create_entity("IfcSIUnit", UnitType="VOLUMEUNIT", Name="CUBIC_METRE")
    units = f.create_entity("IfcUnitAssignment", Units=[mm, m2, m3])

    # --- repères --------------------------------------------------------------
    origin = f.create_entity("IfcCartesianPoint", Coordinates=(0.0, 0.0, 0.0))
    axis_z = f.create_entity("IfcDirection", DirectionRatios=(0.0, 0.0, 1.0))
    axis_x = f.create_entity("IfcDirection", DirectionRatios=(1.0, 0.0, 0.0))
    world = f.create_entity("IfcAxis2Placement3D", Location=origin,
                            Axis=axis_z, RefDirection=axis_x)

    ctx = f.create_entity(
        "IfcGeometricRepresentationContext",
        ContextType="Model", CoordinateSpaceDimension=3,
        Precision=1e-5, WorldCoordinateSystem=world,
    )
    body_ctx = f.create_entity(
        "IfcGeometricRepresentationSubContext",
        ContextIdentifier="Body", ContextType="Model",
        ParentContext=ctx, TargetView="MODEL_VIEW",
    )

    project = f.create_entity("IfcProject", GlobalId=guid(),
                              Name="Demo IFC2PythonPart",
                              UnitsInContext=units, RepresentationContexts=[ctx])

    def placement(x=0.0, y=0.0, z=0.0):
        pt = f.create_entity("IfcCartesianPoint", Coordinates=(x, y, z))
        a2p = f.create_entity("IfcAxis2Placement3D", Location=pt)
        return f.create_entity("IfcLocalPlacement", RelativePlacement=a2p)

    def extrude(profile, depth):
        pos = f.create_entity("IfcAxis2Placement3D", Location=origin)
        solid = f.create_entity("IfcExtrudedAreaSolid", SweptArea=profile,
                                Position=pos, ExtrudedDirection=axis_z,
                                Depth=float(depth))
        return f.create_entity("IfcShapeRepresentation",
                               ContextOfItems=body_ctx, RepresentationIdentifier="Body",
                               RepresentationType="SweptSolid", Items=[solid])

    def rect_profile(x, y):
        p2d = f.create_entity("IfcCartesianPoint", Coordinates=(0.0, 0.0))
        pos = f.create_entity("IfcAxis2Placement2D", Location=p2d)
        return f.create_entity("IfcRectangleProfileDef", ProfileType="AREA",
                               Position=pos, XDim=float(x), YDim=float(y))

    def circle_profile(radius):
        p2d = f.create_entity("IfcCartesianPoint", Coordinates=(0.0, 0.0))
        pos = f.create_entity("IfcAxis2Placement2D", Location=p2d)
        return f.create_entity("IfcCircleProfileDef", ProfileType="AREA",
                               Position=pos, Radius=float(radius))

    def pset(product, name, props):
        items = [
            f.create_entity("IfcPropertySingleValue", Name=k,
                            NominalValue=f.create_entity("IfcText", v))
            for k, v in props.items()
        ]
        ps = f.create_entity("IfcPropertySet", GlobalId=guid(), Name=name,
                             HasProperties=items)
        f.create_entity("IfcRelDefinesByProperties", GlobalId=guid(),
                        RelatedObjects=[product], RelatingPropertyDefinition=ps)

    products = []

    # --- 1. platine 240 x 180 x 15 -------------------------------------------
    plate = f.create_entity(
        "IfcPlate", GlobalId=guid(), Name="Platine 240x180x15",
        Description="Platine d'ancrage, acier S235",
        ObjectPlacement=placement(0.0, 0.0, 0.0),
        Representation=f.create_entity(
            "IfcProductDefinitionShape",
            Representations=[extrude(rect_profile(240, 180), 15)]),
        Tag="PL-001",
    )
    pset(plate, "Pset_Demo", {"Materiau": "S235JR", "Repere": "PL-001",
                              "Finition": "Galvanise a chaud"})
    products.append(plate)

    # --- 2. goujon Ø24 x 160 --------------------------------------------------
    stud = f.create_entity(
        "IfcMechanicalFastener", GlobalId=guid(), Name="Goujon D24 L160",
        Description="Goujon filete soude sur platine",
        ObjectPlacement=placement(0.0, 0.0, 15.0),
        Representation=f.create_entity(
            "IfcProductDefinitionShape",
            Representations=[extrude(circle_profile(12), 160)]),
        Tag="GJ-001",
    )
    pset(stud, "Pset_Demo", {"Materiau": "S355", "Repere": "GJ-001",
                             "Filetage": "M24"})
    products.append(stud)

    # --- structure spatiale ---------------------------------------------------
    storey = f.create_entity("IfcBuildingStorey", GlobalId=guid(),
                             Name="Niveau 0", ObjectPlacement=placement())
    building = f.create_entity("IfcBuilding", GlobalId=guid(),
                               Name="Batiment demo", ObjectPlacement=placement())
    site = f.create_entity("IfcSite", GlobalId=guid(), Name="Site demo",
                           ObjectPlacement=placement())

    def aggregate(parent, children):
        f.create_entity("IfcRelAggregates", GlobalId=guid(),
                        RelatingObject=parent, RelatedObjects=children)

    aggregate(project, [site])
    aggregate(site, [building])
    aggregate(building, [storey])
    f.create_entity("IfcRelContainedInSpatialStructure", GlobalId=guid(),
                    RelatingStructure=storey, RelatedElements=products)

    f.write(path)
    print(f"IFC de demonstration ecrit : {path}")
    for p in products:
        print(f"  - {p.is_a():<22} {p.Name}")


if __name__ == "__main__":
    build(sys.argv[1] if len(sys.argv) > 1 else "examples/sample_insert.ifc")
