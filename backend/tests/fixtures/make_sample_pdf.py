"""Builds a small textbook-like PDF for ingestion tests: TOC page, lesson headings, vector figures, a raster image
and a full-width rule (which must NOT be detected as a figure)."""
from pathlib import Path

import pymupdf


def make_sample_pdf(path: Path) -> Path:
    doc = pymupdf.open()
    # page 1: table of contents (dot leaders -> not lesson headings)
    p = doc.new_page()
    p.insert_text((72, 80), "Table of Contents", fontsize=16)
    p.insert_text((72, 110), "4-2  Parallelism . . . . . . . . . . . . 77", fontsize=11)
    p.insert_text((72, 128), "4-3  Triangle . . . . . . . . . . . . . . 84", fontsize=11)

    # page 2: lesson 4-2 with a vector figure and a page-wide rule
    p = doc.new_page()
    p.insert_text((72, 70), "4-2 Parallelism", fontsize=18)
    p.draw_line((20, 90), (p.rect.width - 20, 90), width=1)  # decorative rule
    p.insert_textbox(pymupdf.Rect(72, 100, 520, 200),
                     "When a transversal cuts two parallel lines, corresponding angles are equal "
                     "and co-interior angles are supplementary.", fontsize=11)
    shape = p.new_shape()
    shape.draw_line((150, 260), (450, 260))
    shape.draw_line((150, 340), (450, 340))
    shape.draw_line((330, 220), (270, 380))
    shape.finish(width=1.5)
    shape.commit()
    p.insert_text((322, 252), "65", fontsize=11)
    p.insert_text((250, 335), "x", fontsize=11)
    p.insert_textbox(pymupdf.Rect(72, 420, 520, 480), "Figure 1: find x using corresponding angles.", fontsize=10)

    # page 3: lesson 4-3 with a triangle and an embedded raster image
    p = doc.new_page()
    p.insert_text((72, 70), "4-3 Triangle", fontsize=18)
    p.insert_textbox(pymupdf.Rect(72, 90, 520, 150), "The sum of the measures of the interior angles of a "
                     "triangle is 180 degrees.", fontsize=11)
    shape = p.new_shape()
    shape.draw_polyline([(150, 330), (400, 330), (300, 180), (150, 330)])
    shape.finish(width=1.5, fill=(0.93, 0.96, 0.96))
    shape.commit()
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 120, 90), False)
    pix.set_rect(pix.irect, (200, 120, 40))
    p.insert_image(pymupdf.Rect(150, 420, 270, 510), pixmap=pix)
    doc.save(path)
    return path
