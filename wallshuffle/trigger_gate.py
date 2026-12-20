"""Rate-limiting gate for externally triggered wallpaper changes (hotkey/timer/CLI).

The gate persists the epoch of the last accepted attempt in
``last_trigger.json`` inside the WallShuffle config directory. Callers must
invoke ``evaluate_and_record`` while holding the wallpaper-change lock so the
check-and-record sequence is atomic across processes.
"""

import json
import logging
import os
import tempfile
from typing import Optional, Tuple

STATE_FILENAME = "last_trigger.json"


def load_last_attempt(state_path: str) -> Optional[float]:
    """Return the persisted last-attempt epoch, or None when missing/corrupt."""
    try:
        with open(state_path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError:
        return None
    except (OSError, ValueError, TypeError) as exc:
        logging.warning(f"Could not read trigger state {state_path}: {exc}")
        return None

    if not isinstance(data, dict):
        return None
    value = data.get("last_attempt_epoch")
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


def save_last_attempt(state_path: str, epoch: float, result: str = "attempt") -> None:
    """Persist the last-attempt epoch atomically (temp file + os.replace)."""
    directory = os.path.dirname(state_path) or "."
    tmp_path = None
    try:
        os.makedirs(directory, mode=0o700, exist_ok=True)
        fd, tmp_path = tempfile.mkstemp(prefix=".last_trigger.", suffix=".tmp", dir=directory)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump({"last_attempt_epoch": epoch, "result": result}, handle)
            handle.flush()
            try:
                os.fsync(handle.fileno())
            except OSError:
                pass
        os.chmod(tmp_path, 0o600)
        os.replace(tmp_path, state_path)
        tmp_path = None
    except OSError as exc:
        logging.warning(f"Could not persist trigger state {state_path}: {exc}")
    finally:
        if tmp_path:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass


def should_run(now: float, last_attempt: Optional[float], cooldown: float) -> Tuple[bool, float]:
    """Return ``(allowed, remaining_seconds)`` for a trigger at ``now``.

    - ``cooldown <= 0`` or a missing timestamp always allows.
    - A clock moved backwards (``now < last_attempt``) allows once instead of
      locking the feature out until wall-clock catches up.
    - Otherwise allow once at least ``cooldown`` seconds have elapsed.
    """
    if cooldown <= 0 or last_attempt is None:
        return True, 0.0
    elapsed = now - last_attempt
    if elapsed < 0:
        return True, 0.0
    if elapsed >= cooldown:
        return True, 0.0
    return False, cooldown - elapsed


def evaluate_and_record(
    state_path: str,
    now: float,
    cooldown: float,
    result: str = "attempt",
) -> Tuple[bool, float]:
    """Check the cooldown and, if allowed, record the attempt epoch.

    Must be called with the wallpaper-change lock held. The attempt is recorded
    before the change runs so failures also enter the cooldown and cannot storm.
    """
    last_attempt = load_last_attempt(state_path)
    allowed, remaining = should_run(now, last_attempt, cooldown)
    if allowed:
        save_last_attempt(state_path, now, result=result)
    return allowed, remaining
