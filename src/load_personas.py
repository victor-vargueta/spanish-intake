import json
from pathlib import Path
from collections import Counter
from schema import IntakeNote, Status
import sys


DEFAULT_PATH = Path(__file__).parent.parent / "data" / "personas.json"
FIELD_NAMES = tuple(IntakeNote.model_fields)
REQUIRED_KEYS = {"id", "name", "style", "opening_line", "volunteers", "behavior", "truth"}
TRUTH_STATUSES = {status.value for status in Status} - {"not_asked"}
EXPECTED_COUNT = 5


def load_rows(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)    
    

def check_persona(p):
    problems = []
    
    if not isinstance(p, dict): 
        return ["persona must be an object"]
    
    missing = set(REQUIRED_KEYS) - set(p)
    if missing:
        problems.append(f"missing keys: {sorted(missing)}")
    extra = set(p) - set(REQUIRED_KEYS)
    if extra:
        problems.append(f"unexpected keys: {sorted(extra)}")
    if missing:
        return problems
    truth = p["truth"]
    if not isinstance(truth, dict):
        problems.append("truth must be an object")
        return problems
    absent = set(FIELD_NAMES) - set(truth)
    if absent:
        problems.append(f"truth is missing fields: {sorted(absent)}")
    surplus = set(truth) - set(FIELD_NAMES)
    if surplus:
        problems.append(f"truth has unexpected keys: {sorted(surplus)}")
    
    statuses = {}
    for field in FIELD_NAMES:
        if field not in truth:
            continue
        entry = truth[field]
        if not isinstance(entry, dict) or {"status", "value"} - set(entry):
            problems.append(f"truth.{field}: needs status and value")
            continue
        status = entry["status"]
        statuses[field] = status
        if status not in TRUTH_STATUSES:
            problems.append(f"truth.{field}: status {status!r} not allowed")
            continue
        value = entry["value"]
        if status == "stated":
            if not isinstance(value, str) or value.strip() == "":
                problems.append(f"truth.{field}: stated needs a non-empty value")
        elif value is not None:
            problems.append(f"truth.{field}: {status} must have value null")
        
    volunteers = p["volunteers"]
    if not isinstance(volunteers, list):
        problems.append("volunteers must be a list")
    else:
        duplicates = [name for name, n in Counter(volunteers).items() if n > 1]
        if duplicates:
            problems.append(f"volunteers has duplicates: {duplicates}")
        for name in volunteers:
            if name not in FIELD_NAMES:
                problems.append(f"volunteers: {name!r} is not a field name.")
                continue
            if statuses.get(name) != "stated":
                problems.append(f"volunteers: {name} must be stated.")
    if statuses.get("chief_complaint") == "stated":
        for fname in ("onset", "location", "severity"):
            if statuses.get(fname) not in ("stated", "patient_unsure"):
                problems.append(f"truth.{fname}: must be stated or patient_unsure when chief_complaint is stated")
    return problems


def check_set(personas):
    problems = []
    if not isinstance(personas, list):
        problems.append("personas must be a list")
        return problems
    if len(personas) != EXPECTED_COUNT:
        problems.append(f"expected {EXPECTED_COUNT} personas, found {len(personas)}")
    ids = [p.get("id") for p in personas if isinstance(p, dict)]
    repeats = [i for i, n in Counter(ids).items() if n > 1]
    if repeats:
        problems.append(f"duplicate ids: {repeats}")
    seen = set()
    for p in personas:
        if not isinstance(p, dict):
            continue
        truth = p.get("truth")
        if not isinstance(truth, dict):
            continue
        for entry in truth.values():
            if isinstance(entry, dict):
                seen.add(entry.get("status"))
    never = TRUTH_STATUSES - seen
    if never:
        problems.append(f"statuses never used: {sorted(never)}")
    return problems


def report(label, problems):
    if not problems:
        print(f"OK: {label}")
    else:
        print(f"FAIL: {label}")
        for problem in problems:
            print(f"    {problem}")
    
    return bool(problems)


def main():
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_PATH
    personas = load_rows(path)
    failed = report('set', check_set(personas))
    if not isinstance(personas, list):
        sys.exit(1)
    for i, p in enumerate(personas):
        label = p.get("id") if isinstance(p, dict) else None
        label = label or f"#{i}"
        failed |= report(label, check_persona(p))
    if failed:
        sys.exit(1)
    else:
        sys.exit(0)


if __name__ == "__main__":
    main()