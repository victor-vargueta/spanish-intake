"""Offline tests for score_judge.py: a tiny hand made manifest and results, no real files, no model calls.

Run: py error_injection\\test_score_judge.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import score_judge as sj  # noqa: E402


def row(item_id, run, error_type, field="", kind="none", direction=""):
    return {"item_id": item_id, "source_run": run, "persona_id": "p_fake", "error_type": error_type,
            "field": field, "expected_kind": kind, "direction": direction}


def finding(field, kind, quote="x", found=True):
    return {"field": field, "kind": kind, "quote": quote, "quote_found": found}


# Run A has a clean control WITH a finding (allergies invented). Run B has a clean control with none.
MANIFEST = {r["item_id"]: r for r in [
    row("c_a", "run_a", "clean"),
    row("c_b", "run_b", "clean"),
    row("exact", "run_a", "invent", "medications", "invented"),
    row("wrong_kind", "run_a", "drop", "onset", "dropped"),
    row("miss", "run_b", "change_value", "severity", "invented"),
    row("baseline", "run_a", "drop", "location", "dropped"),
    row("ambiguous", "run_a", "flip_negation", "allergies", "invented", "stated_to_denied"),
    row("amb_diff", "run_a", "drop", "allergies", "dropped"),
]}
FINDINGS = {
    "c_a": [finding("allergies", "invented")],
    "c_b": [],
    "exact": [finding("medications", "invented"), finding("severity", "dropped")],
    "wrong_kind": [finding("onset", "invented"), finding("onset", "dropped")],
    "miss": [],
    "baseline": [finding("location", "dropped"), finding("allergies", "invented")],
    "ambiguous": [finding("allergies", "invented")],
    "amb_diff": [finding("allergies", "dropped")],
}
TRANSCRIPT = [{"role": "assistant", "text": "¿Toma medicinas?"}, {"role": "patient", "text": "Tomo  OMEPRAZOL."}]


def build():
    results = {i: {"item_id": i, "findings": [dict(f) for f in fs]} for i, fs in FINDINGS.items()}
    joined, changes = sj.join(MANIFEST, results)
    scores = sj.score_all(joined, {i: TRANSCRIPT for i in MANIFEST})
    return {s["item_id"]: s for s in scores}, changes


def test_caught_exact():
    s = build()[0]["exact"]
    assert s["caught_field"] is True and s["caught_exact"] is True and s["kind_confusion"] is False
    assert s["catch_label"] == "clean catch" and s["ambiguity_type"] == ""
    # severity:dropped is off target and the run A control does not have it, so it is new
    assert s["n_off_target"] == 1 and s["n_off_target_new"] == 1 and s["n_off_target_baseline"] == 0


def test_caught_field_wrong_kind():
    s = build()[0]["wrong_kind"]
    assert s["caught_field"] is True and s["caught_exact"] is True  # one of the two kinds is right
    assert s["kinds_on_field"] == "invented;dropped" and s["kind_confusion"] is True


def test_caught_field_only_wrong_kind():
    results = {i: {"item_id": i, "findings": [dict(f) for f in fs]} for i, fs in FINDINGS.items()}
    results["wrong_kind"]["findings"] = [finding("onset", "invented")]
    joined, _ = sj.join(MANIFEST, results)
    s = {x["item_id"]: x for x in sj.score_all(joined, {i: TRANSCRIPT for i in MANIFEST})}["wrong_kind"]
    assert s["caught_field"] is True and s["caught_exact"] is False and s["kind_confusion"] is True


def test_miss():
    s = build()[0]["miss"]
    assert s["caught_field"] is False and s["caught_exact"] is False
    assert s["catch_label"] == "" and s["ambiguity_type"] == ""
    assert s["n_off_target"] == 0 and s["control_id"] == "c_b"


def test_baseline_off_target():
    s = build()[0]["baseline"]
    assert s["control_id"] == "c_a"
    assert s["off_target_labels"] == "allergies:invented=baseline"
    assert s["n_off_target_baseline"] == 1 and s["n_off_target_new"] == 0


def test_ambiguous_same_kind():
    # control c_a has allergies:invented, and the judge's catch here is also allergies:invented
    s = build()[0]["ambiguous"]
    assert s["caught_exact"] is True and s["catch_label"] == "ambiguous" and s["ambiguity_type"] == "same_kind"


def test_ambiguous_different_kind():
    # control c_a has allergies:invented, but the judge's catch here is allergies:dropped
    s = build()[0]["amb_diff"]
    assert s["caught_exact"] is True and s["catch_label"] == "ambiguous" and s["ambiguity_type"] == "different_kind"


def test_clean_with_findings():
    s = build()[0]["c_a"]
    assert s["false_positive"] is True and s["n_findings"] == 1
    assert s["catch_label"] == "" and s["caught_field"] == ""  # corrupted-only columns stay blank


def test_clean_without_findings():
    s = build()[0]["c_b"]
    assert s["false_positive"] is False and s["n_findings"] == 0


def test_summary_counts_only():
    scores = list(build()[0].values())
    text = sj.build_summary(scores, "fake")
    assert "%" not in text and "cost" not in text.lower() and "token" not in text.lower()
    assert "| flip_negation | 1 of 1 | 0 | 1 (ambiguous) | 0 | 0 | 0 |" in text
    assert "| drop | 3 of 3 | 2 | 0 | 1 (amb_diff) | 1 | 0 |" in text
    assert "| clean items with any finding | 1 of 2 |" in text


def test_join_fails_loudly_and_normalizes():
    results = {i: {"item_id": i, "findings": [dict(f) for f in fs]} for i, fs in FINDINGS.items()}
    results["exact"]["findings"][0]["field"] = "Medications"
    _, changes = sj.join(MANIFEST, results)
    assert changes == [("exact", "Medications", "medications")]
    del results["miss"]
    results["extra"] = {"item_id": "extra", "findings": [finding("diagnosis", "invented")]}
    try:
        sj.join(MANIFEST, results)
        raised = False
    except sj.JoinError as e:
        raised = "miss" in str(e) and "extra" in str(e) and "diagnosis" in str(e)
    assert raised


def test_missing_control_fails():
    rows = [row("x", "run_z", "drop", "onset", "dropped")]
    try:
        sj.find_controls(rows)
        raised = False
    except sj.JoinError:
        raised = True
    assert raised


def test_in_patient_lines_uses_judge_normalize():
    assert sj.in_patient_lines("tomo omeprazol", TRANSCRIPT) is True
    assert sj.in_patient_lines("Toma medicinas", TRANSCRIPT) is False  # assistant line only


def test_run_name_without_tag_is_unchanged():
    assert sj.run_name("rubric") == "rubric"
    assert sj.run_name("bare", None) == "bare"


def test_run_name_with_tag_and_bad_tags():
    assert sj.run_name("rubric", "run2") == "rubric_run2"
    for bad in ("", "run 2", "../x", "run_2"):
        try:
            sj.run_name("rubric", bad)
            raised = False
        except ValueError:
            raised = True
        assert raised, bad


def test_output_paths_keep_step20_names_and_add_suffix():
    root = Path("R")
    assert sj.output_paths("rubric", root) == (root / "rubric", root / "rubric_scores.csv", root / "rubric_summary.md")
    folder, csv_path, summary = sj.output_paths(sj.run_name("rubric", "run2"), root)
    assert folder == root / "rubric_run2" and csv_path.name == "rubric_run2_scores.csv" and summary.name == "rubric_run2_summary.md"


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
    print("ALL OK" if failed == 0 else f"{failed} FAILED")
    sys.exit(1 if failed else 0)
