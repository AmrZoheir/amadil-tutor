import xml.etree.ElementTree as ET

import pytest

from app.content.schema import Item
from app.diagrams import describe, parse_spec, render_svg, true_value, validate
from app.tutor.checks import answer_leak
from app.tutor.moves import Move

PARALLEL = {"type": "parallel_transversal", "angle_top_right": 65,
            "labels": [{"line": 1, "position": "top_right", "text": "65°"},
                       {"line": 2, "position": "top_left", "text": "x"}]}

ALL_KINDS = [
    PARALLEL,
    {"type": "triangle", "angles": [{"value": 50, "label": "50°"}, {"value": 70, "label": "70°"},
                                    {"value": 60, "label": "x"}], "side_labels": {"AB": "6 cm"}},
    {"type": "number_line", "min": -5, "max": 5, "points": [{"value": -3, "label": "A"}]},
    {"type": "coordinate_grid", "points": [{"label": "A", "x": 1, "y": 2}, {"label": "B", "x": -3, "y": -1}],
     "segments": [["A", "B"]]},
    {"type": "pie_chart", "sectors": [{"label": "Football", "value": 12}, {"label": "Tennis", "value": 6}]},
]


@pytest.mark.parametrize("raw", ALL_KINDS, ids=lambda r: r["type"])
def test_every_kind_renders_valid_svg_and_validates(raw):
    spec = parse_spec(raw)
    assert validate(spec) == []
    root = ET.fromstring(render_svg(spec, "t"))
    assert root.tag.endswith("svg")
    assert describe(spec)


def test_true_value_from_geometry():
    assert true_value(parse_spec(PARALLEL), "x") == 115
    assert true_value(parse_spec(ALL_KINDS[1]), "x") == 60


def test_validation_catches_wrong_label_and_bad_triangle():
    bad = dict(PARALLEL, labels=[{"line": 2, "position": "top_left", "text": "65°"}])
    assert validate(parse_spec(bad))
    tri = {"type": "triangle", "angles": [{"value": 50}, {"value": 70}, {"value": 70}]}
    assert "sum to 190" in validate(parse_spec(tri))[0]


def test_description_never_states_hidden_values():
    desc = describe(parse_spec(PARALLEL))
    assert "115" not in desc and "65°" in desc and "labelled x" in desc


def _item(answer: str) -> dict:
    return dict(id="t", objective_id="o", unit="u", problem="Find x.", answer=answer, solution_steps=["..."],
                hints=["a", "b", "c", "d"], diagram=PARALLEL)


def test_item_answer_must_agree_with_its_diagram():
    assert Item(**_item("115")).answer == "115"
    with pytest.raises(ValueError, match="diagram gives x = 115"):
        Item(**_item("65"))


def test_numbers_printed_on_the_figure_are_not_leaks(items):
    item = items.get("ang-001")
    assert not answer_leak("Look at the 65° angle at L1.", item, Move.HINT)
    assert answer_leak("So x is 115.", item, Move.HINT)
