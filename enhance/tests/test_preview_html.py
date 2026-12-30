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


def test_thumbnails_link_to_their_figure_in_the_viewer():
    page = render(FILTERS, IMAGES)
    figures = re.findall(r'<figure id="(v-[^"]+)">', page)
    assert len(figures) == len(FILTERS) * len(IMAGES)
    for name in FILTERS:
        for index, image in enumerate(IMAGES, 1):
            figure = f"v-{name}-{index}"
            assert (f'<a href="#{figure}" data-filter="{name}" data-index="{index}">'
                    f'<img src="{name}/{image}"') in page
            assert figure in figures


def test_viewer_is_fixed_css_only_with_empty_state():
    page = render(FILTERS, IMAGES)
    assert "position: fixed" in page
    assert ".viewer figure:target { display: flex; }" in page
    assert ".viewer:has(:target) .empty { display: none; }" in page
    assert 'class="empty"' in page


def test_black_theme_without_external_resources():
    page = render(FILTERS, IMAGES)
    assert not re.search(r'(src|href)="(https?:)?//|http', page)
    assert "--bg: #000;" in page and "#0a1730" not in page


def test_single_inline_script_with_complete_ordered_data_attributes():
    page = render(FILTERS, IMAGES)
    assert len(re.findall(r"<script\b", page)) == 1 and "<script>" in page
    pairs = re.findall(r'data-filter="([^"]+)" data-index="(\d+)"', page)
    expected = [(n, str(i)) for n in FILTERS for i in range(1, len(IMAGES) + 1)]
    assert pairs == expected


def test_keyboard_hint_in_viewer():
    page = render(FILTERS, IMAGES)
    assert "<kbd>←</kbd> <kbd>→</kbd> imagen · <kbd>↑</kbd> <kbd>↓</kbd> filtro" in page
    assert "event.preventDefault()" in page and 'behavior: "smooth"' in page


def test_single_column_below_1000px():
    page = render(FILTERS, IMAGES)
    assert re.search(r"@media \(max-width: 999px\)\s*\{[^@]*position: static", page)


def test_user_text_is_escaped():
    grade = replace(FILTERS["normal"], description='Rojo <b>fuerte</b> & "raro"')
    page = render({"mio": grade}, IMAGES)
    assert "Rojo &lt;b&gt;fuerte&lt;/b&gt; &amp; &quot;raro&quot;" in page
    assert "<b>fuerte</b>" not in page


def test_write_index(tmp_path):
    path = write_index(tmp_path, FILTERS, IMAGES)
    assert path == tmp_path / "index.html"
    assert path.read_text(encoding="utf-8").startswith("<!DOCTYPE html>")
