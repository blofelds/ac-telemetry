"""Tests for the shared /review session short-hash helper and call sites."""

from __future__ import annotations

from ac_telemetry.web.review import REVIEW_HTML
from ac_telemetry.web.review.helpers_js import REVIEW_HELPERS_JS
from ac_telemetry.web.review.styles_views import REVIEW_VIEWS_CSS
from ac_telemetry.web.review.view_all_stints_js import REVIEW_ALL_STINTS_JS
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


def test_progression_sessions_list_renders_session_hash_after_badges() -> None:
    list_start = REVIEW_PROGRESSION_JS.index("const sessionListHtml = comboSessions")
    list_end = REVIEW_PROGRESSION_JS.index(".join(\"\");", list_start)
    list_block = REVIEW_PROGRESSION_JS[list_start:list_end]
    assert "helpers.renderTypePill(s.effective_type, s.is_legacy_blank_type)" in list_block
    assert '(s.gt_confirmed ? helpers.renderGtBadge() : "")' in list_block
    assert "helpers.renderSessionHash(s)" in list_block
    assert list_block.index("helpers.renderTypePill") < list_block.index(
        "helpers.renderGtBadge"
    ) < list_block.index("helpers.renderSessionHash(s)")

    # Pop-under identity lives on the session row; the detail panel does not repeat it.
    detail_start = REVIEW_PROGRESSION_JS.index("function renderSessionDetailHtml")
    detail_end = REVIEW_PROGRESSION_JS.index("function renderProgressionView")
    detail_block = REVIEW_PROGRESSION_JS[detail_start:detail_end]
    assert "Session Detail" not in detail_block
    assert "renderTypePill" not in detail_block
    assert "renderGtBadge" not in detail_block
    assert "renderSessionHash" not in detail_block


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


def test_all_stints_rows_and_cards_render_session_hash_beside_date() -> None:
    table_start = REVIEW_ALL_STINTS_JS.index("function renderDesktopTable")
    table_end = REVIEW_ALL_STINTS_JS.index("function renderPhoneCards")
    table_block = REVIEW_ALL_STINTS_JS[table_start:table_end]
    date_cell = (
        "'<td class=\"all-stints-date\">' + esc(s.date_label) + \" \" + "
        'helpers.renderSessionHash(s) + "</td>"'
    )
    assert date_cell in table_block
    assert table_block.index(date_cell) < table_block.index('"<td>" + esc(s.track) + "</td>"')
    # Inline in the Date cell: no extra column, header, or copy control.
    assert table_block.count("<th>") == 8
    assert table_block.count("renderSessionHash") == 1
    assert "clipboard" not in REVIEW_ALL_STINTS_JS

    cards_start = table_end
    cards_end = REVIEW_ALL_STINTS_JS.index("function renderAllStintsView")
    head_start = REVIEW_ALL_STINTS_JS.index("session-item-head", cards_start)
    head_end = REVIEW_ALL_STINTS_JS.index("session-item-metrics", head_start)
    head_block = REVIEW_ALL_STINTS_JS[head_start:head_end]
    assert head_end < cards_end
    assert head_block.index(
        "helpers.renderTypePill(s.effective_type, s.is_legacy_blank_type)"
    ) < head_block.index("helpers.renderSessionHash(s)")

    css_start = REVIEW_VIEWS_CSS.index(".all-stints-date {")
    assert "white-space: nowrap" in REVIEW_VIEWS_CSS[css_start : css_start + 60]
    assert ".all-stints-date .session-hash { margin-left: 3px; }" in REVIEW_VIEWS_CSS
