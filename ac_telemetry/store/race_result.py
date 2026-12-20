"""Race-only session result fields: opposition, grid, finish.

Practice and technique sessions store blanks. Empty values are allowed on
races; when a value is present it must be a known opposition code or an
integer in range. ``finish_position`` 0 means did not finish.
"""

from __future__ import annotations

from typing import Any

SESSION_TYPE_RACE = "r"

# Named levels in slider order. Codes stay stable if labels are reworded.
OPPOSITION_LEVELS: tuple[tuple[str, str], ...] = (
    ("ve", "Very Easy"),
    ("e", "Easy"),
    ("m", "Medium"),
    ("h", "Hard"),
    ("vh", "Very Hard"),
    ("a", "Alien"),
    ("hu", "Human"),
)
OPPOSITION_CODES = frozenset(code for code, _label in OPPOSITION_LEVELS)
OPPOSITION_LABELS = {code: label for code, label in OPPOSITION_LEVELS}

GRID_MIN = 1
GRID_MAX = 24
FINISH_MIN = 0
FINISH_MAX = 24

RACE_RESULT_FIELDS = ("opposition", "grid_position", "finish_position")


class RaceResultError(ValueError):
    """Opposition, grid, or finish value is present but out of range."""


def _is_blank(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, str) and not value.strip():
        return True
    return False


def normalize_opposition(value: Any) -> str:
    """Return a stable opposition code, or ``\"\"`` when blank."""
    if _is_blank(value):
        return ""
    code = str(value).strip().lower()
    if code not in OPPOSITION_CODES:
        allowed = ", ".join(c for c, _ in OPPOSITION_LEVELS)
        raise RaceResultError(
            f"opposition must be one of {allowed} (got {value!r})"
        )
    return code


def _normalize_int_in_range(
    value: Any, *, field: str, minimum: int, maximum: int
) -> str:
    if _is_blank(value):
        return ""
    if isinstance(value, bool):
        raise RaceResultError(f"{field} must be an integer {minimum}–{maximum}")
    if isinstance(value, int):
        number = value
    else:
        raw = str(value).strip()
        digits = raw[1:] if raw.startswith("-") else raw
        if not digits.isdigit():
            raise RaceResultError(
                f"{field} must be an integer {minimum}–{maximum}"
            )
        number = int(raw, 10)
        # Reject "04" so the CSV value is a plain integer string.
        if raw != str(number):
            raise RaceResultError(
                f"{field} must be an integer {minimum}–{maximum}"
            )
    if number < minimum or number > maximum:
        raise RaceResultError(
            f"{field} must be between {minimum} and {maximum} (got {number})"
        )
    return str(number)


def normalize_grid_position(value: Any) -> str:
    """Return grid ``1``–``24`` as a string, or ``\"\"`` when blank."""
    return _normalize_int_in_range(
        value, field="grid_position", minimum=GRID_MIN, maximum=GRID_MAX
    )


def normalize_finish_position(value: Any) -> str:
    """Return finish ``0``–``24`` as a string (0 = DNF), or ``\"\"`` when blank."""
    return _normalize_int_in_range(
        value, field="finish_position", minimum=FINISH_MIN, maximum=FINISH_MAX
    )


def is_race_session(session_type: Any) -> bool:
    return str(session_type or "").strip().lower() == SESSION_TYPE_RACE


def blank_race_result() -> dict[str, str]:
    return {field: "" for field in RACE_RESULT_FIELDS}


def apply_race_result(
    row: dict[str, Any],
    *,
    opposition: Any = None,
    grid_position: Any = None,
    finish_position: Any = None,
    allow_finish: bool = False,
) -> None:
    """Write race fields onto ``row``. Non-races always store blanks.

    ``None`` leaves a race field unchanged. Empty string clears it.
    Finish is ignored unless ``allow_finish`` (end path only).
    """
    if not is_race_session(row.get("session_type")):
        row.update(blank_race_result())
        return
    if opposition is not None:
        row["opposition"] = normalize_opposition(opposition)
    if grid_position is not None:
        row["grid_position"] = normalize_grid_position(grid_position)
    if allow_finish and finish_position is not None:
        row["finish_position"] = normalize_finish_position(finish_position)
    elif not allow_finish:
        # Start/update must not record a finish; keep whatever is already there.
        row["finish_position"] = str(row.get("finish_position") or "")


def format_race_result_line(
    *,
    session_type: Any = "",
    opposition: Any = "",
    grid_position: Any = "",
    finish_position: Any = "",
) -> str:
    """Short history line, e.g. ``Opposition: Hard · P4 → P2``. Blank parts omitted."""
    if not is_race_session(session_type):
        return ""
    parts: list[str] = []
    code = str(opposition or "").strip().lower()
    label = OPPOSITION_LABELS.get(code)
    if label:
        parts.append("Opposition: " + label)

    grid = str(grid_position or "").strip()
    finish = str(finish_position or "").strip()
    grid_ok = grid.isdigit() and GRID_MIN <= int(grid) <= GRID_MAX
    finish_ok = finish.isdigit() and FINISH_MIN <= int(finish) <= FINISH_MAX

    if grid_ok and finish_ok:
        finish_txt = "DNF" if int(finish) == 0 else "P" + finish
        parts.append("P" + grid + " → " + finish_txt)
    elif grid_ok:
        parts.append("P" + grid)
    elif finish_ok:
        parts.append("DNF" if int(finish) == 0 else "P" + finish)
    return " · ".join(parts)
