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
GRID_SIZE_MIN = 1
GRID_SIZE_MAX = 30

RACE_RESULT_FIELDS = (
    "opposition",
    "grid_position",
    "finish_position",
    "grid_size",
)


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


def normalize_grid_size(value: Any) -> str:
    """Return grid size ``1``–``30`` as a string, or ``\"\"`` when blank."""
    return _normalize_int_in_range(
        value, field="grid_size", minimum=GRID_SIZE_MIN, maximum=GRID_SIZE_MAX
    )


def position_cap(grid_size: Any) -> int:
    """Highest legal grid/finish place. Size wins when set; else the default 24."""
    size = str(grid_size or "").strip()
    if size.isdigit():
        number = int(size)
        if GRID_SIZE_MIN <= number <= GRID_SIZE_MAX:
            return number
    return GRID_MAX


def normalize_grid_position(value: Any, *, grid_size: Any = "") -> str:
    """Return starting grid as a string, or ``\"\"`` when blank.

    Without a grid size the cap is 24. With a size, the cap is that size
    (up to 30).
    """
    return _normalize_int_in_range(
        value,
        field="grid_position",
        minimum=GRID_MIN,
        maximum=position_cap(grid_size),
    )


def normalize_finish_position(value: Any, *, grid_size: Any = "") -> str:
    """Return finish as a string (0 = DNF), or ``\"\"`` when blank.

    ``0`` is always allowed. Other places share the same cap as starting grid.
    """
    return _normalize_int_in_range(
        value,
        field="finish_position",
        minimum=FINISH_MIN,
        maximum=position_cap(grid_size),
    )


def is_race_session(session_type: Any) -> bool:
    return str(session_type or "").strip().lower() == SESSION_TYPE_RACE


def blank_race_result() -> dict[str, str]:
    return {field: "" for field in RACE_RESULT_FIELDS}


def _assert_positions_fit_size(row: dict[str, Any]) -> None:
    size = str(row.get("grid_size") or "").strip()
    if not size:
        return
    cap = position_cap(size)
    grid = str(row.get("grid_position") or "").strip()
    if grid and int(grid) > cap:
        raise RaceResultError(
            f"grid_position must be between {GRID_MIN} and {cap} (got {grid})"
        )
    finish = str(row.get("finish_position") or "").strip()
    if finish and finish != "0" and int(finish) > cap:
        raise RaceResultError(
            f"finish_position must be between {FINISH_MIN} and {cap} (got {finish})"
        )


def apply_race_result(
    row: dict[str, Any],
    *,
    opposition: Any = None,
    grid_position: Any = None,
    finish_position: Any = None,
    grid_size: Any = None,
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
    if grid_size is not None:
        row["grid_size"] = normalize_grid_size(grid_size)
    size = row.get("grid_size") or ""
    if grid_position is not None:
        row["grid_position"] = normalize_grid_position(
            grid_position, grid_size=size
        )
    if allow_finish and finish_position is not None:
        row["finish_position"] = normalize_finish_position(
            finish_position, grid_size=size
        )
    elif not allow_finish:
        # Start/update must not record a finish; keep whatever is already there.
        row["finish_position"] = str(row.get("finish_position") or "")
    _assert_positions_fit_size(row)


def format_race_result_line(
    *,
    session_type: Any = "",
    opposition: Any = "",
    grid_position: Any = "",
    finish_position: Any = "",
    grid_size: Any = "",
) -> str:
    """Short history line, e.g. ``Opposition: Hard · P4/20 → P2``. Blank parts omitted."""
    if not is_race_session(session_type):
        return ""
    parts: list[str] = []
    code = str(opposition or "").strip().lower()
    label = OPPOSITION_LABELS.get(code)
    if label:
        parts.append("Opposition: " + label)

    grid = str(grid_position or "").strip()
    finish = str(finish_position or "").strip()
    size = str(grid_size or "").strip()
    cap = position_cap(size)
    size_ok = size.isdigit() and GRID_SIZE_MIN <= int(size) <= GRID_SIZE_MAX
    grid_ok = grid.isdigit() and GRID_MIN <= int(grid) <= cap
    finish_ok = finish.isdigit() and (
        int(finish) == 0 or (FINISH_MIN < int(finish) <= cap)
    )
    grid_txt = ("P" + grid + ("/" + size if size_ok else "")) if grid_ok else ""

    if grid_ok and finish_ok:
        finish_txt = "DNF" if int(finish) == 0 else "P" + finish
        parts.append(grid_txt + " → " + finish_txt)
    elif grid_ok:
        parts.append(grid_txt)
    elif finish_ok:
        parts.append("DNF" if int(finish) == 0 else "P" + finish)
    return " · ".join(parts)
