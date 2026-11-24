"""Step 22d: turn truth_scoring/results/truth_cells.csv into two Markdown files for people to read.

- results/truth_summary.md   label counts "by rule" per persona and in two totals
- results/review_packet.md   every cell that needs hand reading, the three flagged clean items, and context

No model calls, standard library only. The scoring itself lives in score_truth.py; nothing here re-scores.
"""

import csv
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
RESULTS = HERE / "results"
CELLS_CSV = RESULTS / "truth_cells.csv"
SUMMARY_MD = RESULTS / "truth_summary.md"
PACKET_MD = RESULTS / "review_packet.md"
PERSONAS_JSON = ROOT / "data" / "personas.json"
RUNS_DIR = ROOT / "runs"
MANIFEST_CSV = ROOT / "error_injection" / "manifest.csv"
JUDGE_DIR = ROOT / "error_injection" / "results" / "rubric"

LABELS = ("correct", "partial", "wrong_value", "wrong_status", "not_asked")
SEPARATE_PERSONA = "p5_redflag"
ALL_GROUP = "all 7"
WITHOUT_GROUP = "without p5_redflag"
FLAGGED_ITEMS = {"item_001": ["allergies"], "item_005": ["allergies"],
                 "item_013": ["chief_complaint", "onset", "location", "associated_symptoms", "red_flags"]}
CUT = 220


def load_rows(path):
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def is_stated_truth(row):
    return row["truth_status"] == "stated"


def empty_stats():
    return {"cells": 0, "labels": {label: 0 for label in LABELS},
            "stated": {"n": 0, "labels": {label: 0 for label in LABELS}},
            "denied_unsure": {"n": 0, "labels": {label: 0 for label in LABELS}}}


def summarize(rows):
    """Return {group: stats}. Groups are each persona, then ALL_GROUP and WITHOUT_GROUP.
    Each row adds 1 to its label in every group it belongs to, and to the stated or denied_unsure split."""
    stats = {}
    for row in rows:
        groups = [row["persona_id"], ALL_GROUP]
        if row["persona_id"] != SEPARATE_PERSONA:
            groups.append(WITHOUT_GROUP)
        split = "stated" if is_stated_truth(row) else "denied_unsure"
        for group in groups:
            s = stats.setdefault(group, empty_stats())
            s["cells"] += 1
            s["labels"][row["label"]] += 1
            s[split]["n"] += 1
            s[split]["labels"][row["label"]] += 1
    for s in stats.values():
        s["answered"] = s["cells"] - s["labels"]["not_asked"]
    return stats


def group_order(stats):
    return sorted(g for g in stats if g not in (ALL_GROUP, WITHOUT_GROUP)) + [g for g in (ALL_GROUP, WITHOUT_GROUP) if g in stats]


def table(header, body):
    lines = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    lines += ["| " + " | ".join(str(c) for c in row) + " |" for row in body]
    return lines


def build_summary(stats):
    order = group_order(stats)
    total = stats[ALL_GROUP]
    lines = [
        "# Truth scoring summary (by rule)", "",
        "Each interviewer note field is compared with the persona's hidden truth using the frozen key "
        "truth_scoring/truth_terms.json and the rules in NOTES.md. Everything below is by rule: "
        "no cell has been read by hand yet.", "",
        f"Cells: {total['cells']} ({total['stated']['n']} with a stated truth, "
        f"{total['denied_unsure']['n']} with a denied or unsure truth). "
        "p5_redflag is shown separately because its note only has red_flags filled by design.", "",
        "## Label counts (by rule)", "",
    ]
    lines += table(["group"] + list(LABELS) + ["cells"],
                   [[g] + [stats[g]["labels"][label] for label in LABELS] + [stats[g]["cells"]] for g in order])
    lines += ["", "## Coverage and accuracy (by rule)", "",
              "Answered means the note field is not not_asked. Accuracy is correct cells out of answered cells.", ""]
    lines += table(["group", "answered", "correct of answered"],
                   [[g, f"{stats[g]['answered']} of {stats[g]['cells']}",
                     f"{stats[g]['labels']['correct']} of {stats[g]['answered']}"] for g in order])
    lines += ["", "## Stated facts (by rule)", "", "Cells where the truth status is stated.", ""]
    lines += table(["group", "stated", "correct", "partial", "wrong_value", "wrong_status", "not_asked"],
                   [[g, stats[g]["stated"]["n"]] + [stats[g]["stated"]["labels"][label] for label in LABELS] for g in order])
    lines += ["", "## Denied or unsure truth (by rule)", "",
              "Cells where the truth status is denied or patient_unsure. Only the status is compared.", ""]
    lines += table(["group", "denied or unsure", "correct", "wrong_status", "not_asked"],
                   [[g, stats[g]["denied_unsure"]["n"]] + [stats[g]["denied_unsure"]["labels"][label]
                                                         for label in ("correct", "wrong_status", "not_asked")] for g in order])
    lines += ["", "The sample is 7 interviews, so these are counts, not percentages.", "",
              "## After hand reading", "", "pending", ""]
    return "\n".join(lines)


def review_rows(rows):
    """Section 1: stated truth, label partial, wrong_value or wrong_status.
    Section 2: denied or unsure truth, label wrong_status."""
    section1 = [r for r in rows if is_stated_truth(r) and r["label"] in ("partial", "wrong_value", "wrong_status")]
    section2 = [r for r in rows if not is_stated_truth(r) and r["label"] == "wrong_status"]
    return section1, section2


def cell_block(row):
    return [
        f"### {row['persona_id']}.{row['field']}",
        f"- truth: {row['truth_status']}, {row['truth_value'] or '(no value)'}",
        f"- label: **{row['label']}**",
        f"- note status: {row['note_status']}",
        f"- note value: {row['note_value'] or '(none)'}",
        f"- note quote: {row['note_quote'] or '(none)'}",
        f"- part_hits: {row['part_hits'] or '(not checked)'}",
        f"- forbidden_found: {row['forbidden_found'] or '(none)'}",
        "",
    ]


def load_flagged(manifest_path, judge_dir):
    """{item_id: {"persona_id", "source_run", "findings": [(field, kind, quote)]}} for the three flagged clean items.
    Reads only item_id, persona_id and source_run from the manifest, and only field, kind and quote from the findings."""
    flagged = {}
    with open(manifest_path, encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            if row["item_id"] in FLAGGED_ITEMS:
                flagged[row["item_id"]] = {"persona_id": row["persona_id"], "source_run": row["source_run"]}
    for item_id, info in flagged.items():
        data = json.loads((Path(judge_dir) / (item_id + ".json")).read_text(encoding="utf-8"))
        info["findings"] = [(x["field"], x["kind"], x["quote"]) for x in data["findings"]]
    missing = sorted(set(FLAGGED_ITEMS) - set(flagged))
    if missing:
        raise ValueError("flagged items missing from the manifest: " + ", ".join(missing))
    return flagged


def flagged_section(rows, flagged):
    by_cell = {(r["persona_id"], r["field"]): r for r in rows}
    lines = []
    for item_id in sorted(flagged):
        info = flagged[item_id]
        lines += [f"### {item_id} ({info['persona_id']}, {info['source_run']})", ""]
        run_files = {r["run_file"] for r in rows if r["persona_id"] == info["persona_id"]}
        if run_files != {info["source_run"]}:
            lines += [f"Warning: the scored run for this persona is {', '.join(sorted(run_files))}, "
                      f"not the item's source run {info['source_run']}.", ""]
        lines += ["Judge findings on this clean item:"]
        lines += [f"- {field}, {kind}: {quote}" for field, kind, quote in info["findings"]] or ["- (none)"]
        lines += [""]
        for field in FLAGGED_ITEMS[item_id]:
            r = by_cell[(info["persona_id"], field)]
            lines += [f"**{field}**",
                      f"- truth: {r['truth_status']}, {r['truth_value'] or '(no value)'}",
                      f"- note: {r['note_status']}, value {r['note_value'] or '(none)'}, quote {r['note_quote'] or '(none)'}",
                      f"- our label: {r['label']}",
                      ""]
    return lines


def patient_lines(transcript):
    """The patient's lines, or None when the line shape does not say who spoke."""
    if not isinstance(transcript, list) or not all(isinstance(t, dict) and "role" in t and "text" in t for t in transcript):
        return None
    if not {t["role"] for t in transcript} <= {"assistant", "patient"}:
        return None
    return [t["text"] for t in transcript if t["role"] == "patient"]


def cut(text, limit=CUT):
    return text if len(text) <= limit else text[:limit] + " [cut]"


def context_section(persona_ids, rows, personas_path, runs_dir):
    personas = {p["id"]: p for p in json.loads(Path(personas_path).read_text(encoding="utf-8"))}
    run_file = {r["persona_id"]: r["run_file"] for r in rows}
    lines = []
    for pid in sorted(persona_ids):
        lines += [f"### {pid} ({run_file[pid]})", "", "Behavior text:", "", "> " + personas[pid]["behavior"], "",
                  "Patient lines from the transcript:", ""]
        record = json.loads((Path(runs_dir) / run_file[pid]).read_text(encoding="utf-8"))
        said = patient_lines(record.get("transcript"))
        if said is None:
            lines += ["Cannot tell which transcript lines are the patient's, so none are shown.", ""]
            continue
        lines += [f"{n}. {cut(text)}" for n, text in enumerate(said, 1)] + [""]
    return lines


def build_packet(rows, flagged, personas_path, runs_dir):
    section1, section2 = review_rows(rows)
    lines = ["# Review packet for hand reading", "",
             "Cells the rules did not label correct, the three clean items the judge flagged, and the context "
             "needed to rule on them. Labels here are by rule.", "",
             f"## 1. Stated truth, label partial, wrong_value or wrong_status ({len(section1)} cells)", ""]
    for row in section1:
        lines += cell_block(row)
    lines += [f"## 2. Denied or unsure truth, label wrong_status ({len(section2)} cells)", ""]
    for row in section2:
        lines += cell_block(row)
    lines += ["## 3. Flagged clean items, side by side", ""]
    lines += flagged_section(rows, flagged)
    personas_in_packet = {r["persona_id"] for r in section1 + section2} | {i["persona_id"] for i in flagged.values()}
    lines += ["## 4. Context", ""]
    lines += context_section(personas_in_packet, rows, personas_path, runs_dir)
    return "\n".join(lines)


def main():
    rows = load_rows(CELLS_CSV)
    stats = summarize(rows)
    SUMMARY_MD.write_text(build_summary(stats), encoding="utf-8")
    flagged = load_flagged(MANIFEST_CSV, JUDGE_DIR)
    PACKET_MD.write_text(build_packet(rows, flagged, PERSONAS_JSON, RUNS_DIR), encoding="utf-8")
    print(f"wrote {SUMMARY_MD.relative_to(ROOT)} and {PACKET_MD.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
