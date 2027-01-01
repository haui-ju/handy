"""The static previews page (pure HTML generation)."""
from __future__ import annotations

import re

from enhance_shared.grading import DEFAULT_LUT_DIRS, FILTERS_DIR, load_filters
from enhance_shared.preview_html import render, write_index

FILTERS = load_filters(FILTERS_DIR, DEFAULT_LUT_DIRS).filters
IMAGES = ["1.jpg", "2.jpg", "3.jpg"]


def test_one_cell_per_image_grouped_by_filter_with_numbers():
    page = render(FILTERS, IMAGES)
    cells = re.findall(
        r'<a class="cell" href="([^"]+)" target="_blank" data-filter="([^"]+)" '
        r'data-index="(\d+)" data-number="(\d+)">', page)
    expected = [(f"{n}/{image}", n, str(i), str(num))
                for num, n in enumerate(FILTERS, 1) for i, image in enumerate(IMAGES, 1)]
    assert cells == expected
    assert '<img src="normal/1.jpg" alt="normal · cuadro 1"' in page


def test_three_checkboxes_all_checked():
    page = render(FILTERS, IMAGES)
    boxes = re.findall(r'<input type="checkbox" name="frame" value="(\d)"( checked)?>', page)
    assert boxes == [("1", " checked"), ("2", " checked"), ("3", " checked")]
    assert all(f"Cuadro {i}" in page for i in (1, 2, 3))


def test_viewer_hidden_with_close_button_and_escape():
    page = render(FILTERS, IMAGES)
    assert '<aside class="viewer" hidden>' in page
    assert 'aria-label="Cerrar"' in page and "✕" in page
    assert '"Escape"' in page


def test_black_theme_without_external_resources():
    page = render(FILTERS, IMAGES)
    assert not re.search(r'(src|href)="(https?:)?//|http', page)
    assert "--bg: #000;" in page and "#0a1730" not in page


def test_single_inline_script_without_external_src():
    page = render(FILTERS, IMAGES)
    assert len(re.findall(r"<script\b", page)) == 1 and "<script>" in page
    assert "event.preventDefault()" in page


def test_mosaic_has_no_gap_and_keeps_aspect_ratio():
    page = render(FILTERS, IMAGES)
    assert "gap: 0;" in page and "minmax(260px, 1fr)" in page
    assert "object-fit: cover" not in page
    assert ".cell img { display: block; width: 100%; height: auto;" in page


def test_label_is_number_and_name_only():
    page = render(FILTERS, IMAGES)
    assert "<b>1 normal</b>" in page and "<i>" not in page
    assert "rgba(0,0,0,.85)" in page


def test_user_text_is_escaped():
    page = render({'a<b>"x"': FILTERS["normal"]}, IMAGES)
    assert 'a&lt;b&gt;&quot;x&quot;' in page and 'a<b>' not in page


def test_write_index(tmp_path):
    path = write_index(tmp_path, FILTERS, IMAGES)
    assert path == tmp_path / "index.html"
    assert path.read_text(encoding="utf-8").startswith("<!DOCTYPE html>")


def test_recommended_cells_and_note():
    page = render(FILTERS, IMAGES, {"invierno": "tinte <cálido>", "natural": "buen color"})
    assert page.count('class="cell rec"') == 6
    assert 'title="tinte &lt;cálido&gt;"' in page and "<cálido>" not in page
    note = page[page.index('<div class="recs">'):page.index('<div class="app">')]
    assert "★ Recomendados" in note and note.index("invierno") < note.index("natural")


def test_no_note_without_recommendations():
    page = render(FILTERS, IMAGES)
    assert '<div class="recs">' not in page and 'class="cell rec"' not in page
