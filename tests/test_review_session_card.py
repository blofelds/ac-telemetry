"""Tests for the shared Review session card body and its call sites."""

from __future__ import annotations

from ac_telemetry.web.review import REVIEW_HTML
from ac_telemetry.web.review.helpers_js import REVIEW_HELPERS_JS
from ac_telemetry.web.review.styles_views import REVIEW_VIEWS_CSS


def _card_fn() -> str:
    start = REVIEW_HELPERS_JS.index("function renderSessionCardBody(session, state, options)")
    end = REVIEW_HELPERS_JS.index("function currentTheme()", start)
    return REVIEW_HELPERS_JS[start:end]


def test_session_card_body_is_exported_with_text_helpers() -> None:
    for name in ("renderSessionCardBody,", "sessionIqrText,", "sessionLapsText,"):
        assert name in REVIEW_HELPERS_JS
    assert "function renderSessionCardBody(session, state, options)" in REVIEW_HTML
    assert '(s.iqr_ms / 1000).toFixed(3) + "s" : "--"' in REVIEW_HELPERS_JS
    assert 'if (trimOutliers && s.outlier_count > 0) return s.visible_lap_count + "/" + s.lap_count;' in REVIEW_HELPERS_JS


def test_session_card_body_head_groups_pill_gt_hash_then_empty_tag() -> None:
    fn = _card_fn()
    head = fn[fn.index("session-item-head") : fn.index("session-item-notes")]
    order = [
        "session-item-title",
        "renderTypePill(s.effective_type, s.is_legacy_blank_type)",
        "(s.gt_confirmed ? renderGtBadge() : \"\")",
        "renderSessionHash(s)",
        "badge-empty\">0 laps",
    ]
    positions = [head.index(marker) for marker in order]
    assert positions == sorted(positions)


def test_session_card_body_title_follows_show_combo() -> None:
    fn = _card_fn()
    assert "const showCombo = opts.showCombo !== false;" in fn
    assert 'showCombo ? s.date_label + " · " + s.track + " · " + s.car : s.date_label' in fn
    assert '(showCombo ? " combo-title" : "")' in fn
    assert "escapeHtml(title)" in fn


def test_session_card_body_notes_escape_and_one_line_option() -> None:
    fn = _card_fn()
    assert "const oneLineNotes = opts.notesLines === 1;" in fn
    assert '(oneLineNotes ? " notes-one-line" : "")' in fn
    assert 'escapeHtml(s.notes || "No session notes")' in fn
    assert "+ s.notes" not in fn
    assert fn.index("session-item-notes") < fn.index("renderRaceResultLine(s)")


def test_session_card_body_metrics_are_best_median_iqr_laps() -> None:
    fn = _card_fn()
    metrics = fn[fn.index("session-item-metrics") :]
    labels = ['"Best"', '"Median"', '"IQR"', '"Laps"']
    positions = [metrics.index(label) for label in labels]
    assert positions == sorted(positions)
    assert 's.best_ms != null ? " best" : ""' in metrics
    assert "sessionLapsText(s, !!(state && state.trimOutliers))" in metrics


def test_session_card_css_one_line_notes_and_phone_combo_title() -> None:
    start = REVIEW_VIEWS_CSS.index(".session-item-notes.notes-one-line {")
    block = REVIEW_VIEWS_CSS[start : REVIEW_VIEWS_CSS.index("}", start)]
    assert "white-space: nowrap" in block
    assert "text-overflow: ellipsis" in block
    assert "overflow: hidden" in block

    phone = REVIEW_VIEWS_CSS[REVIEW_VIEWS_CSS.rindex("@media (max-width: 520px)") :]
    assert ".session-item-title.combo-title { flex-basis: 100%; }" in phone
    assert ".session-item-main { width: 100%; }" in phone
    assert "tire" not in REVIEW_HELPERS_JS.lower()
