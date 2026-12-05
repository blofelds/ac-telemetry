"""Lock Practice/Race labels without parenthesised p/r code suffixes."""

from __future__ import annotations

from ac_telemetry.web import STATUS_HTML
from ac_telemetry.web.accuracy import ACCURACY_HELPER_HTML
from ac_telemetry.web.review import REVIEW_HTML
from ac_telemetry.web.review.helpers_js import REVIEW_HELPERS_JS
from ac_telemetry.web.review.view_activity_js import REVIEW_ACTIVITY_JS
from ac_telemetry.web.review.view_progression_js import REVIEW_PROGRESSION_JS
from ac_telemetry.web.review.view_pvr_js import REVIEW_PVR_JS
from ac_telemetry.web.review.view_stints_js import REVIEW_STINTS_JS

_FORBIDDEN_SUFFIXES = (
    "Practice (p)",
    "Race (r)",
    "Practice (P)",
    "Race (R)",
    "session (p)",
    "session (r)",
)


def test_review_type_pills_omit_parenthesised_codes() -> None:
    assert "sessionTypeLabel" in REVIEW_HELPERS_JS
    assert 'effectiveType === "t"' in REVIEW_HELPERS_JS
    assert "Race (r)" not in REVIEW_HELPERS_JS
    assert "Practice (p)" not in REVIEW_HELPERS_JS
    assert "Technique (t)" not in REVIEW_HELPERS_JS
    assert "Race session (r)" not in REVIEW_HELPERS_JS
    assert "Practice session (p)" not in REVIEW_HELPERS_JS
    assert "grouped under Practice (p)" not in REVIEW_HELPERS_JS
    assert 'class="pill-type' in REVIEW_HELPERS_JS
    assert "renderTypePill" in REVIEW_HELPERS_JS


def test_review_filter_buttons_omit_parenthesised_codes() -> None:
    assert 'data-type="p">Practice</button>' in REVIEW_HTML
    assert 'data-type="r">Race</button>' in REVIEW_HTML
    assert 'data-type="t">Technique</button>' in REVIEW_HTML
    assert "Practice (p)" not in REVIEW_HTML
    assert "Race (r)" not in REVIEW_HTML
    assert "Technique (t)" not in REVIEW_HTML


def test_review_chart_and_section_labels_omit_parenthesised_codes() -> None:
    assert 'name: "Practice"' in REVIEW_ACTIVITY_JS
    assert 'name: "Race"' in REVIEW_ACTIVITY_JS
    assert 'name: "Technique"' in REVIEW_ACTIVITY_JS
    assert "Weekly Seat-Time: Practice, Race &amp; Technique Laps" in REVIEW_ACTIVITY_JS
    assert "Practice vs Race Pace &amp; Consistency Breakdown" in REVIEW_PVR_JS
    assert "No combos with both Practice and Race sessions" in REVIEW_PVR_JS
    assert "helpers.sessionTypeLabel(s.effective_type)" in REVIEW_PROGRESSION_JS
    assert "helpers.sessionTypeLabel(s.effective_type)" in REVIEW_STINTS_JS
    assert "effective_type.toUpperCase()" not in REVIEW_PROGRESSION_JS
    assert "effective_type.toUpperCase()" not in REVIEW_STINTS_JS
    for blob in (REVIEW_ACTIVITY_JS, REVIEW_PVR_JS, REVIEW_PROGRESSION_JS, REVIEW_STINTS_JS):
        for forbidden in _FORBIDDEN_SUFFIXES:
            assert forbidden not in blob
        assert "Technique (t)" not in blob


def test_phone_and_accuracy_surfaces_omit_parenthesised_type_suffixes() -> None:
    for blob in (STATUS_HTML, ACCURACY_HELPER_HTML):
        for forbidden in (
            "Practice (p)",
            "Race (r)",
            "Practice (P)",
            "Race (R)",
            "Technique (t)",
        ):
            assert forbidden not in blob
    # Stored filter/API values remain letter codes; only visible labels change.
    assert 'data-type="p"' in REVIEW_HTML
    assert 'data-type="r"' in REVIEW_HTML
    assert 'data-type="t"' in REVIEW_HTML
