"""Offline tests for quote_audit.py on fake data: plain asserts, no run files, no model calls.

Run: py quote_audit\\test_quote_audit.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from quote_audit import normalize, patient_turns, find_quote, audit_record, pairs_markdown  # noqa: E402

TRANSCRIPT = [
    {"role": "assistant", "text": "Hola"},
    {"role": "patient", "text": "Me duele la cabeza"},
    {"role": "assistant", "text": "¿Le corre a otra parte?"},
    {"role": "patient", "text": "No, solamente ahí"},
    {"role": "assistant", "text": "¿Otros síntomas?"},
    {"role": "patient", "text": "Ninguno   que yo SIENTA"},
]


def note(**fields):
    base = {name: {"status": "not_asked", "value": None, "evidence_quote": None}
            for name in ("chief_complaint", "onset", "location", "severity", "associated_symptoms", "medications", "allergies", "red_flags")}
    base.update(fields)
    return base


def test_normalize():
    assert normalize("  Pérdida   DE ") == "perdida de"
    assert normalize("ahí") == "ahi"


def test_patient_turns_count_from_one():
    assert [(t, i) for t, i, _ in patient_turns(TRANSCRIPT)] == [(1, 1), (2, 3), (3, 5)]


def test_find_quote_ignores_case_accents_spaces():
    assert find_quote("ninguno que yo sienta", TRANSCRIPT) == [(3, 5)]
    assert find_quote("solamente ahi", TRANSCRIPT) == [(2, 3)]
    assert find_quote("no me duele nada", TRANSCRIPT) == []
    assert find_quote("", TRANSCRIPT) == []


def test_find_quote_skips_assistant_text():
    assert find_quote("otra parte", TRANSCRIPT) == []


def test_audit_record_skips_not_asked_and_records_turn():
    record = {"transcript": TRANSCRIPT, "note": note(
        chief_complaint={"status": "stated", "value": "headache", "evidence_quote": "me duele la cabeza"},
        associated_symptoms={"status": "denied", "value": None, "evidence_quote": "no, solamente ahi"},
        allergies={"status": "patient_unsure", "value": None, "evidence_quote": "no se"},
    )}
    rows = audit_record("fake", record)
    assert [r["field"] for r in rows] == ["chief_complaint", "associated_symptoms", "allergies"]
    assert rows[0]["quote_in_patient_text"] and rows[0]["turn"] == "1"
    assert rows[1]["turn"] == "2"
    assert rows[2]["quote_in_patient_text"] is False and rows[2]["turn"] == ""


def test_pairs_markdown_shows_question_before_quote():
    record = {"transcript": TRANSCRIPT, "note": note(
        associated_symptoms={"status": "denied", "value": None, "evidence_quote": "no, solamente ahi"})}
    text = pairs_markdown([(audit_record("fake", record), record)])
    assert "1 fields marked denied or patient_unsure (1 denied, 0 patient_unsure)" in text
    assert 'question before: "¿Le corre a otra parte?"' in text


if __name__ == "__main__":
    tests = [(name, fn) for name, fn in sorted(globals().items()) if name.startswith("test_")]
    failed = 0
    for name, fn in tests:
        try:
            fn()
            print("OK  ", name)
        except AssertionError:
            failed += 1
            print("FAIL", name)
    print(f"{len(tests) - failed} of {len(tests)} passed")
    sys.exit(1 if failed else 0)
