from __future__ import annotations

from typing import Annotated, Literal, Union

from pydantic import BaseModel, Field, TypeAdapter

Quadrant = Literal["top_left", "top_right", "bottom_left", "bottom_right"]


class NumberLinePoint(BaseModel):
    value: float
    label: str
    show_value: bool = True  # False when the value is the unknown


class NumberLine(BaseModel):
    type: Literal["number_line"]
    min: float
    max: float
    step: float = 1
    points: list[NumberLinePoint] = Field(default_factory=list)


class AngleLabel(BaseModel):
    line: Literal[1, 2]
    position: Quadrant
    text: str  # "65°" for a given value, or a single symbol like "x" for an unknown


class ParallelTransversal(BaseModel):
    """Two horizontal parallel lines (1 on top, 2 below) cut by a transversal.

    `angle_top_right` is the TRUE measure of the angle above each line, right of the transversal. It drives the
    drawing and the validation; it is never printed unless a label says so.
    """
    type: Literal["parallel_transversal"]
    angle_top_right: float = Field(gt=0, lt=180)
    line_names: tuple[str, str] = ("L1", "L2")
    labels: list[AngleLabel] = Field(default_factory=list)


class TriangleAngle(BaseModel):
    value: float  # true measure
    label: str | None = None  # "50°", "x", or None for unlabelled


class Triangle(BaseModel):
    type: Literal["triangle"]
    vertices: tuple[str, str, str] = ("A", "B", "C")
    angles: tuple[TriangleAngle, TriangleAngle, TriangleAngle]
    side_labels: dict[str, str] = Field(default_factory=dict)  # {"AB": "5 cm"}


class GridPoint(BaseModel):
    label: str
    x: float
    y: float
    show_coords: bool = True


class CoordinateGrid(BaseModel):
    type: Literal["coordinate_grid"]
    xmin: int = -5
    xmax: int = 5
    ymin: int = -5
    ymax: int = 5
    points: list[GridPoint] = Field(default_factory=list)
    segments: list[tuple[str, str]] = Field(default_factory=list)


class PieSector(BaseModel):
    label: str
    value: float = Field(gt=0)


class PieChart(BaseModel):
    type: Literal["pie_chart"]
    title: str | None = None
    sectors: list[PieSector]
    show_percent: bool = True


DiagramSpec = Annotated[
    Union[NumberLine, ParallelTransversal, Triangle, CoordinateGrid, PieChart], Field(discriminator="type")
]
_ADAPTER = TypeAdapter(DiagramSpec)


def parse_spec(raw: dict) -> NumberLine | ParallelTransversal | Triangle | CoordinateGrid | PieChart:
    return _ADAPTER.validate_python(raw)
