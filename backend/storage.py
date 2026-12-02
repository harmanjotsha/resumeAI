import json
import os
import tempfile
import threading
from pathlib import Path
from typing import Dict, List


_lock = threading.Lock()


def history_file() -> Path:
    configured = os.getenv("HISTORY_PATH")
    if configured:
        return Path(configured)
    return Path(__file__).resolve().parents[1] / "data" / "history.json"


def read_history() -> List[Dict[str, object]]:
    path = history_file()
    if not path.exists():
        return []
    try:
        with path.open("r", encoding="utf-8") as handle:
            value = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        raise RuntimeError("Matching history could not be read.") from exc
    if not isinstance(value, list):
        raise RuntimeError("Matching history file has an invalid structure.")
    return value


def save_history(record: Dict[str, object]) -> None:
    path = history_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    with _lock:
        records = read_history()
        records.insert(0, record)
        temporary_path = None
        try:
            with tempfile.NamedTemporaryFile(
                "w", encoding="utf-8", dir=str(path.parent), delete=False
            ) as handle:
                temporary_path = handle.name
                json.dump(records[:500], handle, ensure_ascii=False, indent=2)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temporary_path, str(path))
        except OSError as exc:
            if temporary_path and os.path.exists(temporary_path):
                os.unlink(temporary_path)
            raise RuntimeError("Matching result could not be saved to history.") from exc
