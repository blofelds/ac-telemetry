"""Tests for the reusable inline-SVG line and bar chart primitives."""

from __future__ import annotations

from ac_telemetry.web.review import REVIEW_HTML
from ac_telemetry.web.review.svg_bar_js import REVIEW_SVG_BAR_JS
from ac_telemetry.web.review.svg_line_js import REVIEW_SVG_LINE_JS
from ac_telemetry.web.review.svg_place_js import REVIEW_SVG_PLACE_JS


def test_inline_svg_primitives_embedded_without_external_chart_libs() -> None:
    assert "http://www.w3.org/2000/svg" in REVIEW_SVG_LINE_JS
    assert "mountInteractiveLinePlot" in REVIEW_HTML
    assert "mountInteractiveBarPlot" in REVIEW_HTML
    assert "mountInteractivePlacePlot" in REVIEW_HTML
    assert "chart-legend" in REVIEW_SVG_LINE_JS
    assert "chart-caption" in REVIEW_SVG_LINE_JS
    assert "chart-caption" in REVIEW_SVG_BAR_JS
    assert "chart-caption" in REVIEW_SVG_PLACE_JS
    # Place charts keep P1 at the top and label a DNF without a finish marker.
    assert "P1 is at the top of the axis" in REVIEW_SVG_PLACE_JS
    assert "fill: dnf ? palette.red : palette.accent" in REVIEW_SVG_PLACE_JS
    assert '}, "DNF")' in REVIEW_SVG_PLACE_JS
    assert "if (finish != null)" in REVIEW_SVG_PLACE_JS
    assert 'i === categories.length - 1 ? "end"' in REVIEW_SVG_PLACE_JS
    assert "Phone viewBox stays near CSS pixels" in REVIEW_SVG_PLACE_JS
    assert "Two-line phone ticks keep" in REVIEW_SVG_PLACE_JS
    assert 'svgEl("tspan"' in REVIEW_SVG_PLACE_JS
    assert "setHover(activeIndex)" in REVIEW_SVG_PLACE_JS
    assert ".legend-dot { border-radius: 999px; }" in REVIEW_HTML
    for forbidden in ("chart.js", "plotly", "echarts", "highcharts", "d3.min.js", "unpkg.com", "cdn.jsdelivr"):
        assert forbidden not in REVIEW_HTML.lower()
