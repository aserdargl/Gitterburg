"""Split the sample box with the spline interface and keep the equation's solid phase."""

import numpy as np
from OCP.BRep import BRep_Builder
from OCP.BRepAlgoAPI import BRepAlgoAPI_Splitter
from OCP.BRepBndLib import BRepBndLib
from OCP.BRepCheck import BRepCheck_Analyzer
from OCP.BRepClass3d import BRepClass3d_SolidClassifier
from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
from OCP.Bnd import Bnd_Box
from OCP.GProp import GProp_GProps
from OCP.BRepGProp import BRepGProp
from OCP.TopAbs import TopAbs_IN, TopAbs_SOLID
from OCP.TopExp import TopExp_Explorer
from OCP.TopTools import TopTools_ListOfShape
from OCP.TopoDS import TopoDS, TopoDS_Compound
from OCP.gp import gp_Pnt

from tools.tpms_equation_step_constants import CLASSIFIER_ATTEMPTS, CLASSIFIER_CLEARANCE, SPLIT_FUZZY_MM


def phase_solid(field, shell, box_size, seed=7):
    """Return the solid phase (equation < level) and split diagnostics."""
    box = BRepPrimAPI_MakeBox(gp_Pnt(0, 0, 0), *map(float, box_size)).Solid()
    pieces = _split(box, shell)
    rng = np.random.default_rng(seed)
    kept, volumes = [], dict(solid=0.0, void=0.0, unclassified=0.0)
    for piece in pieces:
        label = _classify(field, piece, rng)
        volumes[label] += volume(piece)
        if label == "solid":
            kept.append(piece)
    if not kept:
        raise ValueError("No solid-phase region found after splitting.")
    shape = kept[0] if len(kept) == 1 else _compound(kept)
    return shape, dict(split_pieces=len(pieces), solid_bodies=len(kept),
                       valid=BRepCheck_Analyzer(shape).IsValid(), **{f"{k}_volume_mm3": v for k, v in volumes.items()})


def volume(shape):
    properties = GProp_GProps()
    BRepGProp.VolumeProperties_s(shape, properties)
    return properties.Mass()


def _split(box, shell):
    arguments, tools = TopTools_ListOfShape(), TopTools_ListOfShape()
    arguments.Append(box)
    tools.Append(shell)
    splitter = BRepAlgoAPI_Splitter()
    splitter.SetArguments(arguments)
    splitter.SetTools(tools)
    splitter.SetFuzzyValue(SPLIT_FUZZY_MM)
    splitter.SetRunParallel(True)
    splitter.Build()
    if not splitter.IsDone():
        raise ValueError("Box split by TPMS interface failed.")
    explorer, solids = TopExp_Explorer(splitter.Shape(), TopAbs_SOLID), []
    while explorer.More():
        solids.append(TopoDS.Solid_s(explorer.Current()))
        explorer.Next()
    return solids


def _classify(field, solid, rng):
    """Sample interior points clearly away from the surface and read the equation sign."""
    bounds = Bnd_Box()
    BRepBndLib.Add_s(solid, bounds)
    low, high = np.asarray(bounds.CornerMin().Coord()), np.asarray(bounds.CornerMax().Coord())
    clearance = CLASSIFIER_CLEARANCE * field.cell_size
    for point in rng.uniform(low, high, size=(CLASSIFIER_ATTEMPTS, 3)):
        if float(field.distance_estimate(point)) < clearance:
            continue
        classifier = BRepClass3d_SolidClassifier(solid, gp_Pnt(*map(float, point)), 1.0e-7)
        if classifier.State() == TopAbs_IN:
            return "solid" if float(field.value(point)) < 0 else "void"
    return "unclassified"


def _compound(shapes):
    builder, compound = BRep_Builder(), TopoDS_Compound()
    builder.MakeCompound(compound)
    for shape in shapes:
        builder.Add(compound, shape)
    return compound
