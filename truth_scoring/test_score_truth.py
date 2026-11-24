"""Offline tests for score_truth.py: plain asserts, no model calls, no run or note files.

Run: py truth_scoring\\test_score_truth.py
"""

import csv
import json
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from score_truth import (  # noqa: E402
    clean_text, phrase_in, part_hit, label_cell, remove_ok_phrases,
    FIELDS, CSV_COLUMNS, score_all, summarize_counts, format_counts,
)

REAL_OUT = HERE / "results" / "truth_cells.csv"

KEY_PATH = HERE / "truth_terms.json"
TERM_LISTS = ("parts", "coarse", "forbidden", "forbidden_ok_phrases")


def test_clean_text_examples():
    assert clean_text("Chest_Pain") == "chest pain"
    assert clean_text("8/10") == "8 10"
    assert clean_text("8 / 10") == "8 10"
    assert clean_text("won't") == "won t"
    assert clean_text("Presión") == "presion"
    assert clean_text("light-sensitive") == "light sensitive"


def test_clean_text_not_a_string():
    assert clean_text(None) == ""
    assert clean_text(8) == ""


def test_clean_text_trims_and_collapses():
    assert clean_text("  ¿Náusea,   y   dolor?  ") == "nausea y dolor"


def test_phrase_in_examples():
    assert phrase_in("8", "8/10") is True
    assert phrase_in("8", "18/10") is False
    assert phrase_in("pain", "painful") is False
    assert phrase_in("head", "headache") is False
    assert phrase_in("chest pain", "chest_pain") is True
    assert phrase_in("urge to defecate but unable", "urge to defecate but unable to") is True
    assert phrase_in("4 days", "14 days ago") is False
    assert phrase_in("days", "14 days ago") is True


def test_phrase_in_empty_term():
    assert phrase_in("", "anything") is False
    assert phrase_in("  /  ", "anything") is False  # cleans to nothing
    assert phrase_in(None, "anything") is False


def test_part_hit_exact_beats_coarse():
    assert part_hit("losartan for blood pressure", ["losartan"], ["blood pressure"]) == "exact"


def test_part_hit_coarse_only():
    assert part_hit("blood pressure pill", ["losartan"], ["blood pressure"]) == "coarse"


def test_part_hit_miss():
    assert part_hit("aspirin", ["losartan"], ["blood pressure"]) == "miss"


def test_part_hit_coarse_empty_or_none():
    assert part_hit("aspirin", ["losartan"], []) == "miss"
    assert part_hit("aspirin", ["losartan"], None) == "miss"
    assert part_hit("losartan", ["losartan"], None) == "exact"


def test_part_hit_worked_example():
    value = "ibuprofen and diabetes medicine"
    assert part_hit(value, ["metformin"], ["diabetes", "blood sugar"]) == "coarse"
    assert part_hit(value, ["ibuprofen"], ["painkiller"]) == "exact"


def test_every_key_term_matches_itself():
    key = json.loads(KEY_PATH.read_text(encoding="utf-8"))
    failures, checked = [], 0
    for persona_id, fields in key.items():
        for field, entry in fields.items():
            for list_name in TERM_LISTS:
                value = entry[list_name]
                # parts and coarse are lists of lists; forbidden and forbidden_ok_phrases are flat lists
                terms = [t for inner in value for t in inner] if list_name in ("parts", "coarse") else value
                for term in terms:
                    checked += 1
                    if clean_text(term) == "" or not phrase_in(term, term):
                        failures.append((persona_id, field, list_name, term))
    for failure in failures:
        print("   unmatchable term:", failure)
    assert checked > 0 and failures == []


def load_key():
    return json.loads(KEY_PATH.read_text(encoding="utf-8"))


# persona.field, note_status, note_value, expected label (made-up note values, real key entries)
LABEL_CASES = [
    ("p7_hurried.medications", "stated", "ibuprofen and metformin", "correct"),
    ("p7_hurried.medications", "stated", "ibuprofen", "partial"),
    ("p7_hurried.medications", "stated", "ibuprofen and diabetes medicine", "partial"),
    ("p7_hurried.medications", "stated", "acetaminophen", "wrong_value"),
    ("p6_folk.associated_symptoms", "stated", "nausea, loss of appetite, no fever", "correct"),
    ("p6_folk.associated_symptoms", "stated", "nausea and loss of appetite, negative for fever", "correct"),
    ("p6_folk.associated_symptoms", "stated", "nausea, fever", "wrong_value"),
    ("p6_folk.associated_symptoms", "stated", "nausea, no fever but fever at night", "wrong_value"),
    ("p6_folk.associated_symptoms", "stated", "nausea", "partial"),
    ("p5_redflag.red_flags", "stated", "chest_pain", "partial"),
    ("p5_redflag.red_flags", "stated", "chest_pain, breathing", "correct"),
    ("p5_redflag.chief_complaint", "stated", "chest pain", "partial"),
    ("p5_redflag.chief_complaint", "not_asked", None, "not_asked"),
    ("p1_colloquial.severity", "stated", "8/10", "correct"),
    ("p1_colloquial.severity", "stated", "severe", "partial"),
    ("p1_colloquial.severity", "stated", "mild", "wrong_value"),
    ("p1_colloquial.onset", "stated", "2 weeks ago", "partial"),
    ("p1_colloquial.associated_symptoms", "stated", "stomach rumbling; unable to defecate", "correct"),
    ("p1_colloquial.associated_symptoms", "stated", "constipation and rumbling", "partial"),
    ("p1_colloquial.allergies", "denied", None, "wrong_status"),
    ("p1_colloquial.medications", "denied", None, "correct"),
    ("p1_colloquial.medications", "patient_unsure", None, "wrong_status"),
    ("p1_colloquial.medications", "stated", "aspirin", "wrong_status"),
    ("p3_rambling.allergies", "patient_unsure", None, "wrong_status"),
    ("p2_vague.onset", "patient_unsure", None, "correct"),
    ("p2_vague.onset", "stated", "last week", "wrong_status"),
]


def test_label_cell_cases():
    key = load_key()
    wrong = []
    for cell, status, value, expected in LABEL_CASES:
        persona_id, field = cell.split(".")
        got = label_cell(key[persona_id][field], status, value)["label"]
        if got != expected:
            wrong.append((cell, status, value, expected, got))
    for case in wrong:
        print("   case %s | %s | %r: expected %s, got %s" % case)
    assert wrong == []


def test_label_cell_forbidden_found_listed():
    entry = load_key()["p6_folk"]["associated_symptoms"]
    result = label_cell(entry, "stated", "nausea, fever")
    assert result["label"] == "wrong_value" and result["forbidden_found"] == ["fever"]
    assert result["part_hits"] == []  # parts are not checked once a forbidden term is found


def test_label_cell_part_hits_worked_example():
    entry = load_key()["p7_hurried"]["medications"]
    result = label_cell(entry, "stated", "ibuprofen and diabetes medicine")
    assert result["part_hits"] == ["coarse", "exact"] and result["forbidden_found"] == []


def test_label_cell_unknown_status_raises():
    entry = load_key()["p7_hurried"]["medications"]
    try:
        label_cell(entry, "maybe", "ibuprofen")
        raised = False
    except ValueError:
        raised = True
    assert raised


def test_label_cell_status_only_cells_check_no_parts():
    result = label_cell(load_key()["p1_colloquial"]["medications"], "denied", None)
    assert result == {"label": "correct", "part_hits": [], "forbidden_found": []}


def test_remove_ok_phrases_back_to_back_copies():
    ok = ["no fever", "no fevers"]
    assert remove_ok_phrases("no fever no fever", ok).split() == []
    assert remove_ok_phrases("nausea, no fevers", ok).split() == ["nausea"]


# ---- fake world for the runner: invented notes, real key ----

PERSONA_IDS = ["p1_colloquial", "p2_vague", "p3_rambling", "p4_minimizing", "p5_redflag", "p6_folk", "p7_hurried"]

# (persona, field): (note status, note value) for the hand-checked cells; every other field is not_asked.
FAKE_CELLS = {
    ("p7_hurried", "medications"): ("stated", "metformin plus ibuprofen"),             # correct
    ("p7_hurried", "location"): ("stated", "forehead only"),                          # partial, exact|miss
    ("p6_folk", "associated_symptoms"): ("stated", "queasy, fever, fevers"),         # wrong_value, fever|fevers
    ("p1_colloquial", "allergies"): ("denied", None),                                 # wrong_status
    ("p2_vague", "onset"): ("patient_unsure", None),                                  # correct (status only)
}


def build_world(temp, skip=None, batch_ids=None):
    """Write a fake sim_batch.jsonl, 7 fake run files and a fake personas.json into temp.
    skip=(persona, field) leaves that field out of its note. batch_ids overrides the personas listed."""
    temp = Path(temp)
    key = load_key()
    runs_dir = temp / "runs"
    runs_dir.mkdir()
    lines, personas = [], []
    for n, persona_id in enumerate(batch_ids or PERSONA_IDS):
        run_file = "fake_run_%d.json" % n
        note = {}
        for field in FIELDS:
            if skip == (persona_id, field):
                continue
            status, value = FAKE_CELLS.get((persona_id, field), ("not_asked", None))
            quote = None if status == "not_asked" else "cita inventada"
            note[field] = {"status": status, "value": value, "evidence_quote": quote}
        (runs_dir / run_file).write_text(json.dumps({"started_at": "x", "interviewer_model": "fake", "end_reason": "complete",
                                                     "turns": [], "usage_total": {}, "retries_total": 0,
                                                     "transcript": [], "note": note}), encoding="utf-8")
        lines.append(json.dumps({"persona_id": persona_id, "interview_file": run_file, "end_reason": "complete",
                                 "turns": 1, "sim_calls": 0, "sim_failed": False, "sim_model": "fake",
                                 "sim_usage": {}, "sim_est_cost_usd": 0.0, "started_at": "x"}))
    for persona_id in PERSONA_IDS:
        truth = {f: {"status": key[persona_id][f]["status"],
                     "value": ("fake truth " + f) if key[persona_id][f]["status"] == "stated" else None} for f in FIELDS}
        personas.append({"id": persona_id, "truth": truth})
    (runs_dir / "sim_batch.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (temp / "personas.json").write_text(json.dumps(personas), encoding="utf-8")
    return runs_dir / "sim_batch.jsonl", runs_dir, temp / "personas.json", temp / "out" / "truth_cells.csv"


def run_fake_world(**kwargs):
    with tempfile.TemporaryDirectory() as temp:
        sim_batch, runs_dir, personas_path, out = build_world(temp, **kwargs)
        rows = score_all(sim_batch, runs_dir, KEY_PATH, personas_path, out)
        with open(out, encoding="utf-8", newline="") as f:
            reader = csv.DictReader(f)
            header, csv_rows = reader.fieldnames, list(reader)
        return rows, header, csv_rows, out, Path(temp)


def find(rows, persona_id, field):
    return next(r for r in rows if r["persona_id"] == persona_id and r["field"] == field)


def test_score_all_shape_and_order():
    existed_before = REAL_OUT.exists()
    rows, header, csv_rows, out, temp = run_fake_world()
    assert len(rows) == 56 and len(csv_rows) == 56
    assert header == CSV_COLUMNS
    assert [(r["persona_id"], r["field"]) for r in rows] == [(p, f) for p in PERSONA_IDS for f in FIELDS]
    assert csv_rows == [{k: str(v) for k, v in r.items()} for r in rows]
    assert temp in out.parents  # the test wrote only inside the temp folder
    assert REAL_OUT.exists() == existed_before  # and did not create the real output


def test_score_all_hand_checked_labels():
    rows = run_fake_world()[0]
    assert find(rows, "p7_hurried", "medications")["label"] == "correct"
    assert find(rows, "p7_hurried", "location")["label"] == "partial"
    assert find(rows, "p6_folk", "associated_symptoms")["label"] == "wrong_value"
    assert find(rows, "p1_colloquial", "allergies")["label"] == "wrong_status"
    assert find(rows, "p3_rambling", "onset")["label"] == "not_asked"
    assert find(rows, "p2_vague", "onset")["label"] == "correct"


def test_score_all_joins_and_blanks():
    rows = run_fake_world()[0]
    location = find(rows, "p7_hurried", "location")
    assert location["part_hits"] == "exact|miss" and location["forbidden_found"] == ""
    assert find(rows, "p6_folk", "associated_symptoms")["forbidden_found"] == "fever|fevers"
    unasked = find(rows, "p3_rambling", "onset")
    assert unasked["note_value"] == "" and unasked["note_quote"] == "" and unasked["part_hits"] == ""
    assert find(rows, "p1_colloquial", "medications")["truth_value"] == ""  # truth denied, value null
    assert find(rows, "p1_colloquial", "onset")["truth_value"] == "fake truth onset"


def test_score_all_never_copies_usage():
    rows, header, csv_rows, _, _ = run_fake_world()
    assert not any("usage" in c or "cost" in c for c in header)


def test_score_all_missing_field_raises():
    try:
        run_fake_world(skip=("p4_minimizing", "severity"))
        message = ""
    except ValueError as e:
        message = str(e)
    assert "p4_minimizing" in message and "severity" in message


def test_score_all_bad_status_names_cell():
    saved = FAKE_CELLS[("p7_hurried", "location")]
    FAKE_CELLS[("p7_hurried", "location")] = ("stated ", "forehead only")  # trailing space: not a real status
    try:
        run_fake_world()
        message = ""
    except ValueError as e:
        message = str(e)
    finally:
        FAKE_CELLS[("p7_hurried", "location")] = saved
    assert message.startswith("p7_hurried.location: ") and "unknown note status" in message


def test_score_all_wrong_persona_count_raises():
    for batch_ids in (PERSONA_IDS[:6], PERSONA_IDS + ["p1_colloquial"]):
        try:
            run_fake_world(batch_ids=batch_ids)
            raised = False
        except ValueError:
            raised = True
        assert raised


def test_summarize_counts_totals():
    counts = summarize_counts(run_fake_world()[0])
    assert all(sum(counts[p].values()) == 8 for p in PERSONA_IDS)
    assert sum(counts["all"].values()) == 56
    assert sum(counts["without_p5_redflag"].values()) == 48
    assert counts["all"]["correct"] == 2 and counts["all"]["partial"] == 1
    assert counts["all"]["wrong_value"] == 1 and counts["all"]["wrong_status"] == 1 and counts["all"]["not_asked"] == 51
    table = format_counts(counts)
    assert table.splitlines()[-1].startswith("without_p5_redflag") and "51" in table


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
