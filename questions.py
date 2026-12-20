import json
from pathlib import Path

_by_id = {}

# 1. База: короткие ответы из legacy
try:
    from legacy_questions import QUESTIONS as _LEGACY
    for q in _LEGACY:
        _by_id[q["id"]] = q
except ImportError:
    pass

# 2. Переопределения из data/*.json
data_dir = Path(__file__).parent / "data"
if data_dir.exists():
    for f in sorted(data_dir.glob("*.json")):
        try:
            with open(f, "r", encoding="utf-8") as fp:
                for q in json.load(fp):
                    _by_id[q["id"]] = q
        except Exception as e:
            print(f"WARN: не удалось прочитать {f.name}: {e}")

QUESTIONS = sorted(_by_id.values(), key=lambda q: q["id"])
