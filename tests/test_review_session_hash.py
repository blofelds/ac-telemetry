"""Tests for the shared /review session short-hash helper and call sites."""

from __future__ import annotations

from ac_telemetry.web.review import REVIEW_HTML
from ac_telemetry.web.review.helpers_js import REVIEW_HELPERS_JS
from ac_telemetry.web.review.styles_views import REVIEW_VIEWS_CSS
from ac_telemetry.web.review.view_overview_js import REVIEW_OVERVIEW_JS
from ac_telemetry.web.review.view_progression_js import REVIEW_PROGRESSION_JS


def test_review_helpers_expose_session_hash4_matching_phone_convention() -> None:
    assert "function sessionHash4(session)" in REVIEW_HELPERS_JS
    assert "function renderSessionHash(session)" in REVIEW_HELPERS_JS
    assert 'id.slice(0, 4)' in REVIEW_HELPERS_JS
    assert 'return id ? id.slice(0, 4) : "----"' in REVIEW_HELPERS_JS
    assert 'class="session-hash"' in REVIEW_HELPERS_JS
    assert "sessionHash4," in REVIEW_HELPERS_JS
    assert "renderSessionHash," in REVIEW_HELPERS_JS
    assert "sessionHash4(session)" in REVIEW_HTML
    assert "renderSessionHash(session)" in REVIEW_HTML


def test_review_session_hash_style_is_quiet_secondary_text() -> None:
    assert ".session-hash {" in REVIEW_VIEWS_CSS
    assert "color: var(--text-muted);" in REVIEW_VIEWS_CSS
    css_start = REVIEW_VIEWS_CSS.index(".session-hash {")
    css_end = REVIEW_VIEWS_CSS.index("}", css_start)
    block = REVIEW_VIEWS_CSS[css_start:css_end]
    assert "var(--text-muted)" in block
    assert "font-variant-numeric: tabular-nums" in block
    assert ".session-hash {" in REVIEW_HTML


def test_progression_sessions_list_and_detail_render_session_hash_after_badges() -> None:
    list_start = REVIEW_PROGRESSION_JS.index("const sessionListHtml = comboSessions")
    list_end = REVIEW_PROGRESSION_JS.index(".join(\"\");", list_start)
    list_block = REVIEW_PROGRESSION_JS[list_start:list_end]
    assert "helpers.renderTypePill(s.effective_type, s.is_legacy_blank_type)" in list_block
    assert '(s.gt_confirmed ? helpers.renderGtBadge() : "")' in list_block
    assert "helpers.renderSessionHash(s)" in list_block
    assert list_block.index("helpers.renderTypePill") < list_block.index(
        "helpers.renderGtBadge"
    ) < list_block.index("helpers.renderSessionHash(s)")

    detail_start = REVIEW_PROGRESSION_JS.index("Session Detail · ")
    detail_end = REVIEW_PROGRESSION_JS.index("Notes: ", detail_start)
    detail_block = REVIEW_PROGRESSION_JS[detail_start:detail_end]
    assert "helpers.renderTypePill(inspected.effective_type" in detail_block
    assert "(inspected.gt_confirmed ? helpers.renderGtBadge() : \"\")" in detail_block
    assert "helpers.renderSessionHash(inspected)" in detail_block
    assert detail_block.index("renderTypePill") < detail_block.index(
        "renderGtBadge"
    ) < detail_block.index("renderSessionHash(inspected)")


def test_overview_recent_session_buttons_render_session_hash_after_badges() -> None:
    start = REVIEW_OVERVIEW_JS.index("const recentItemsHtml")
    end = REVIEW_OVERVIEW_JS.index(".join(\"\");", start)
    block = REVIEW_OVERVIEW_JS[start:end]
    head_start = block.index("session-item-head")
    head_block = block[head_start:]
    assert "helpers.renderTypePill(s.effective_type, s.is_legacy_blank_type)" in head_block
    assert "gtTag" in head_block
    assert "helpers.renderSessionHash(s)" in head_block
    assert head_block.index("helpers.renderTypePill") < head_block.index("gtTag") < head_block.index(
        "helpers.renderSessionHash(s)"
    )
    # Keep empty-lap badge after the quiet hash so type / GT / hash stay grouped.
    assert head_block.index("helpers.renderSessionHash(s)") < head_block.index("emptyTag")


def test_overview_pb_matrix_rows_render_pb_session_hash_after_badges() -> None:
    start = REVIEW_OVERVIEW_JS.index("let matrixRowsHtml")
    end = REVIEW_OVERVIEW_JS.index(".join(\"\");", start)
    block = REVIEW_OVERVIEW_JS[start:end]
    assert "pb_session_id" in block
    assert "sessionsById[row.pb_session_id]" in REVIEW_OVERVIEW_JS
    assert "pbIdentityHtml" in block
    assert (
        "helpers.renderTypePill(pbSession.effective_type, pbSession.is_legacy_blank_type)"
        in block
    )
    assert "(pbSession.gt_confirmed ? helpers.renderGtBadge() : \"\")" in block
    assert "helpers.renderSessionHash(pbSession)" in block
    assert block.index("renderTypePill(pbSession") < block.index(
        "renderGtBadge()"
    ) < block.index("renderSessionHash(pbSession)")
