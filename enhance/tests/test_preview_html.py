"""The static previews page (pure HTML generation)."""
from __future__ import annotations

import re
from dataclasses import replace

from enhancer.grading import DEFAULT_LUT_DIRS, FILTERS_DIR, load_filters
from enhancer.preview_html import render, write_index

FILTERS = load_filters(FILTERS_DIR, DEFAULT_LUT_DIRS).filters
IMAGES = ["1.jpg", "2.jpg", "3.jpg"]


def test_one_numbered_card_per_filter_in_terminal_order():
    page = render(FILTERS, IMAGES)
    numbers = [int(n) for n in re.findall(r'<span class="num">(\d+)</span>', page)]
    names = re.findall(r"<h2>([^<]+)</h2>", page)
    assert numbers == list(range(1, len(FILTERS) + 1))
    assert names == list(FILTERS)


def test_three_linked_images_per_card():
    page = render(FILTERS, IMAGES)
    for name in FILTERS:
        for image in IMAGES:
            assert f'<a href="{name}/{image}" target="_blank"><img src="{name}/{image}"' in page


def test_static_navy_page_without_scripts():
    page = render(FILTERS, IMAGES)
    assert "<script" not in page and "http" not in page
    assert "--bg: #0a1730" in page


def test_user_text_is_escaped():
    grade = replace(FILTERS["normal"], description='Rojo <b>fuerte</b> & "raro"')
    page = render({"mio": grade}, IMAGES)
    assert "Rojo &lt;b&gt;fuerte&lt;/b&gt; &amp; &quot;raro&quot;" in page
    assert "<b>fuerte</b>" not in page


def test_write_index(tmp_path):
    path = write_index(tmp_path, FILTERS, IMAGES)
    assert path == tmp_path / "index.html"
    assert path.read_text(encoding="utf-8").startswith("<!DOCTYPE html>")
