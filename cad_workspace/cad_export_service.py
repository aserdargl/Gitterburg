"""Exact CAD and manufacturing-mesh exports for the main2 workspace."""

from __future__ import annotations

from pathlib import Path

from OCP.IFSelect import IFSelect_RetDone
from OCP.Quantity import Quantity_Color, Quantity_TOC_RGB
from OCP.STEPCAFControl import STEPCAFControl_Writer
from OCP.STEPControl import STEPControl_AsIs, STEPControl_Writer
from OCP.TCollection import TCollection_ExtendedString
from OCP.TDataStd import TDataStd_Name
from OCP.TDocStd import TDocStd_Document
from OCP.XCAFDoc import XCAFDoc_ColorGen, XCAFDoc_DocumentTool

from services.result import Result
from services.three_mf_package import build_3mf_package

from .cad_kernel import CadSurfaceTessellator


class CadExportService:
    """Export the exact BRep or its explicitly derived manufacturing mesh."""

    def __init__(self, cad_kernel: CadSurfaceTessellator) -> None:
        self.cad_kernel = cad_kernel

    def export_step(self, path: Path, shape: object) -> Result[Path]:
        """Write an exact geometry-only STEP file."""
        try:
            writer = STEPControl_Writer()
            if writer.Transfer(shape, STEPControl_AsIs) != IFSelect_RetDone:
                return Result.fail("STEP transfer failed.")
            return _write_step(writer, path)
        except Exception as error:
            return Result.fail(f"STEP export failed: {error}")

    def export_xde_step(self, path: Path, shape: object, name: str) -> Result[Path]:
        """Write exact STEP geometry with XDE name and color metadata."""
        try:
            document = _xde_document(shape, name)
            writer = _xde_writer()
            if not writer.Transfer(document):
                return Result.fail("XDE STEP transfer failed.")
            return _write_step(writer, path)
        except Exception as error:
            return Result.fail(f"XDE STEP export failed: {error}")

    def export_3mf(
        self, path: Path, shape: object, name: str = "Gitterburg Model",
    ) -> Result[Path]:
        """Write the derived indexed CAD mesh as a standards-compliant 3MF package."""
        tessellation = self.cad_kernel.tessellate(shape)
        if not tessellation.is_success or tessellation.value is None:
            return Result.fail(tessellation.error or "CAD tessellation failed.")
        try:
            destination = path.with_suffix(".3mf")
            destination.write_bytes(build_3mf_package(*tessellation.value, object_name=name))
            return Result.ok(destination)
        except Exception as error:
            return Result.fail(f"3MF export failed: {error}")


def _xde_document(shape: object, name: str) -> TDocStd_Document:
    document = TDocStd_Document(TCollection_ExtendedString("Gitterburg XDE"))
    shape_tool = XCAFDoc_DocumentTool.ShapeTool_s(document.Main())
    color_tool = XCAFDoc_DocumentTool.ColorTool_s(document.Main())
    label = shape_tool.AddShape(shape, False)
    TDataStd_Name.Set_s(label, TCollection_ExtendedString(name))
    color = Quantity_Color(0.72, 0.78, 0.86, Quantity_TOC_RGB)
    color_tool.SetColor(label, color, XCAFDoc_ColorGen)
    return document


def _xde_writer() -> STEPCAFControl_Writer:
    writer = STEPCAFControl_Writer()
    writer.SetColorMode(True)
    writer.SetNameMode(True)
    return writer


def _write_step(writer, path: Path) -> Result[Path]:
    destination = path.with_suffix(".step")
    if writer.Write(str(destination)) != IFSelect_RetDone:
        return Result.fail("STEP writer could not create the file.")
    return Result.ok(destination)
