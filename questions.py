import json
from pathlib import Path

_base = Path(__file__).parent
_by_id = {}
_loaded_json = []
_errors = []

# 1. База: legacy
try:
    from legacy_questions import QUESTIONS as _LEGACY
    for q in _LEGACY:
        _by_id[int(q["id"])] = q
except Exception as e:
    print(f"WARN legacy: {e}")

# 2. JSON: и корень, и папка data
for _dir in [_base, _base / "data"]:
    if _dir.exists():
        for _f in sorted(_dir.glob("*.json")):
            try:
                with open(_f, "r", encoding="utf-8") as fp:
                    data = json.load(fp)
                if isinstance(data, list):
                    for q in data:
                        _by_id[int(q["id"])] = q
                    _loaded_json.append(_f.name)
                    print(f"INFO: loaded {len(data)} from {_f}")
            except Exception as e:
                _errors.append(f"{_f.name}: {e}")
                print(f"ERROR JSON {_f}: {e}")

QUESTIONS = sorted(_by_id.values(), key=lambda q: int(q["id"]))

print(f"INFO: total questions = {len(QUESTIONS)}; json files = {_loaded_json}; errors = {_errors}")
if QUESTIONS:
    print(f"INFO: Q1 answer length = {len(QUESTIONS[0].get('answer',''))}")
