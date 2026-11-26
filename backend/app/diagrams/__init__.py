"""Structured diagrams: authored as specs, rendered to SVG, described in words, and checked for geometric truth.

Why specs instead of images: the tutor (and the model) can "see" the diagram through its exact text description,
the verifier can check every labelled value against the geometry, and the unknown's true value is computed from
the figure — so an item's answer is verified by the diagram itself.
"""
from app.diagrams.describe import describe
from app.diagrams.render import render_svg
from app.diagrams.spec import DiagramSpec, parse_spec
from app.diagrams.validate import true_value, validate

__all__ = ["DiagramSpec", "parse_spec", "render_svg", "describe", "validate", "true_value"]
