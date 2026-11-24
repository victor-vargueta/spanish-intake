"""Offline tests for make_summary.py on a small invented set of rows. No real files, no model calls.

Run: py truth_scoring\\test_make_summary.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from make_summary import (  # noqa: E402
    summarize, build_summary, review_rows, cell_block, patient_lines, cut, ALL_GROUP, WITHOUT_GROUP, LABELS,
)

PERSONAS = ["p1_colloquial", "p2_vague", "p3_rambling", "p4_minimizing", "p5_redflag", "p6_folk", "p7_hurried"]
FIELDS = ["chief_complaint", "onset", "location", "severity", "associated_symptoms", "medications", "allergies", "red_flags"]


def make_row(persona_id, field, truth_status, label):
    return {"persona_id": persona_id, "run_file": "fake.json", "field": field, "truth_status": truth_status,
            "truth_value": "fake truth" if truth_status == "stated" else "", "note_status": "stated",
            "note_value": "fake value", "note_quote": "cita", "label": label, "part_hits": "", "forbidden_found": ""}


def invented_rows():
    """56 rows: the first 5 fields have a stated truth, the last 3 a denied truth. Labels cycle so all 5 appear;
    p5_redflag gets not_asked on 7 fields, as in the real design."""
    rows = []
    for p_index, persona_id in enumerate(PERSONAS):
        for f_index, field in enumerate(FIELDS):
            truth = "stated" if f_index < 5 else "denied"
            if persona_id == "p5_redflag":
                label = "partial" if field == "red_flags" else "not_asked"
            elif truth == "stated":
                label = LABELS[(p_index + f_index) % 4]  # correct, partial, wrong_value, wrong_status
            else:
                label = ("correct", "wrong_status")[(p_index + f_index) % 2]
            rows.append(make_row(persona_id, field, truth, label))
    return rows


def test_counts_per_persona_and_totals():
    stats = summarize(invented_rows())
    assert all(sum(stats[p]["labels"].values()) == 8 and stats[p]["cells"] == 8 for p in PERSONAS)
    assert sum(stats[ALL_GROUP]["labels"].values()) == 56
    assert sum(stats[WITHOUT_GROUP]["labels"].values()) == 48
    assert stats["p5_redflag"]["labels"]["not_asked"] == 7 and stats["p5_redflag"]["answered"] == 1


def test_stated_and_denied_partition_cells():
    stats = summarize(invented_rows())
    for group, s in stats.items():
        assert s["stated"]["n"] + s["denied_unsure"]["n"] == s["cells"]
        assert sum(s["stated"]["labels"].values()) == s["stated"]["n"]
        assert sum(s["denied_unsure"]["labels"].values()) == s["denied_unsure"]["n"]
        for label in LABELS:
            assert s["stated"]["labels"][label] + s["denied_unsure"]["labels"][label] == s["labels"][label]
    assert stats[ALL_GROUP]["stated"]["n"] == 35 and stats[ALL_GROUP]["denied_unsure"]["n"] == 21


def test_section1_only_non_correct_stated():
    rows = invented_rows()
    section1, section2 = review_rows(rows)
    assert section1 and all(r["truth_status"] == "stated" and r["label"] in ("partial", "wrong_value", "wrong_status")
                            for r in section1)
    assert all(r["truth_status"] != "stated" and r["label"] == "wrong_status" for r in section2)
    expected1 = sum(1 for r in rows if r["truth_status"] == "stated" and r["label"] not in ("correct", "not_asked"))
    assert len(section1) == expected1


def test_summary_has_pending_and_by_rule():
    text = build_summary(summarize(invented_rows()))
    assert text.rstrip().endswith("## After hand reading\n\npending")
    assert "(by rule)" in text and "pending" in text


def test_no_usage_cost_or_tokens_mentioned():
    rows = invented_rows()
    text = build_summary(summarize(rows)) + "\n".join(line for r in review_rows(rows)[0] for line in cell_block(r))
    lowered = text.lower() + " " + " ".join(rows[0]).lower()
    assert "usage" not in lowered and "cost" not in lowered and "token" not in lowered


def test_no_em_or_en_dashes():
    text = build_summary(summarize(invented_rows()))
    assert chr(0x2013) not in text and chr(0x2014) not in text  # en dash and em dash


def test_patient_lines_and_cut():
    transcript = [{"role": "assistant", "text": "hola"}, {"role": "patient", "text": "me duele"}]
    assert patient_lines(transcript) == ["me duele"]
    assert patient_lines([{"speaker": "x", "text": "y"}]) is None
    assert patient_lines([{"role": "doctor", "text": "y"}]) is None
    assert cut("a" * 10) == "a" * 10 and cut("a" * 300) == "a" * 220 + " [cut]"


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
