"""Step 23a: compare bare_fields with rubric run 1 and rubric run 2. Makes no model calls.

Reads (never writes): manifest.csv, results/<run>_scores.csv and results/<run>/*.json for the three runs,
and the file names in results/bare/ (only to count the usable bare items).
Writes: results/bare_vs_rubric.md and results/review_packet_bare_fields.md.

Run: py error_injection\\compare_bare.py
"""

import csv
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
RESULTS = HERE / "results"
MANIFEST_PATH = HERE / "manifest.csv"
RUNS = (("rubric run 1", "rubric"), ("rubric run 2", "rubric_run2"), ("bare_fields", "bare_fields"))
ERROR_TYPES = (("drop", 7), ("flip_negation", 7), ("invent", 7), ("change_value", 5))
REAL_GAP = 2  # rule (ii): rubric run 1 and run 2 differed on 2 of 33 items


def load_manifest(path=MANIFEST_PATH):
    with open(path, encoding="utf-8", newline="") as f:
        return {row["item_id"]: row for row in csv.DictReader(f)}


def load_scores(name):
    with open(RESULTS / f"{name}_scores.csv", encoding="utf-8", newline="") as f:
        return {row["item_id"]: row for row in csv.DictReader(f)}


def load_findings(name):
    """{item_id: findings list} from results/<name>/*.json."""
    out = {}
    for path in sorted((RESULTS / name).glob("*.json")):
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        out[data["item_id"]] = data["findings"]
    return out


def failed_items(manifest, findings):
    """Items with no usable reply: in the manifest but with no result file. Rule (i) counts them as a miss
    on a planted item and as not flagged on a clean item, which the counts below already do because a
    missing item adds nothing to caught or flagged."""
    return sorted(set(manifest) - set(findings))


def metrics(manifest, scores, findings):
    """Counts for one run. Trace: 26 planted items, 25 with caught_exact True -> caught 25."""
    planted = [i for i in manifest if manifest[i]["error_type"] != "clean"]
    clean = [i for i in manifest if manifest[i]["error_type"] == "clean"]
    caught = lambda ids: sum(1 for i in ids if i in scores and scores[i]["caught_exact"] == "True")
    out = {"caught": caught(planted)}
    for error_type, _ in ERROR_TYPES:
        out[error_type] = caught([i for i in planted if manifest[i]["error_type"] == error_type])
    out["clean_flagged"] = sum(1 for i in clean if findings.get(i))
    out["clean_findings"] = sum(len(findings.get(i, [])) for i in clean)
    out["failed"] = len(failed_items(manifest, findings))
    return out


def pair_set(findings):
    return {(f["field"], f["kind"]) for f in findings}


def is_real(value, rubric_value):
    """Rule (ii): a gap is real only if it is at least 2. Trace: 25 vs 26 -> gap 1 -> False; 9 vs 7 -> gap 2 -> True."""
    return abs(value - rubric_value) >= REAL_GAP


def gap_sentence(label, value, run1, run2):
    """One sentence for one metric, against both rubric runs."""
    parts = []
    for name, rubric_value in (("rubric run 1", run1), ("rubric run 2", run2)):
        verdict = "real" if is_real(value, rubric_value) else "not real"
        parts.append(f"{name} {rubric_value} (gap {abs(value - rubric_value)}, {verdict})")
    return f"{label}: bare_fields {value} against " + " and ".join(parts) + f" under rule (ii), which needs a gap of at least {REAL_GAP}."


def finding_lines(findings):
    if not findings:
        return ["  - (no findings)"]
    return [f"  - {f['field']}, {f['kind']}: \"{f['quote']}\"" for f in findings]


def build_comparison(manifest, by_run, bare_usable, bare_total):
    m = {label: by_run[label]["metrics"] for label, _ in RUNS}
    labels = [label for label, _ in RUNS]
    lines = ["# bare_fields vs rubric", "",
             "This compares the judge with the bare_fields prompt against the rubric prompt on the same 33 frozen items "
             "(26 with one planted error, 7 clean). Rubric run 1 is the Step 20 result; rubric run 2 is a rerun of the same "
             "prompt in Step 23a. The rules were frozen at tag step23a-rules2-frozen, before bare_fields was run.", "",
             "A planted error counts as caught when the judge reports it on the planted field with the expected kind. "
             "A clean note counts as flagged when the judge reports anything on it. A failed item is one with no usable "
             "reply after 3 attempts; it counts as a miss or as not flagged (rule (i)).", "",
             "## Planted errors caught on the right field and kind", "",
             "| error type | out of | " + " | ".join(labels) + " |", "|---|---|" + "---|" * len(labels)]
    for error_type, n in ERROR_TYPES:
        lines.append(f"| {error_type} | {n} | " + " | ".join(str(m[l][error_type]) for l in labels) + " |")
    lines.append("| all | 26 | " + " | ".join(str(m[l]["caught"]) for l in labels) + " |")
    lines += ["", "## Clean notes", "",
              "| measure | " + " | ".join(labels) + " |", "|---|" + "---|" * len(labels),
              "| clean notes flagged, out of 7 | " + " | ".join(str(m[l]["clean_flagged"]) for l in labels) + " |",
              "| findings on the 7 clean notes | " + " | ".join(str(m[l]["clean_findings"]) for l in labels) + " |",
              "| failed items, out of 33 | " + " | ".join(str(m[l]["failed"]) for l in labels) + " |",
              "", "## Run to run noise", "",
              f"Rubric run 1 and rubric run 2 have a different set of (field, kind) findings on {by_run['noise']} of 33 items. "
              f"So rule (ii) counts a bare_fields vs rubric gap as real only if it is at least {REAL_GAP} items.", "",
              "## Rule (ii), one sentence per metric", ""]
    rows = [("Caught, all types", "caught")] + [(f"Caught, {t}", t) for t, _ in ERROR_TYPES] + \
           [("Clean notes flagged", "clean_flagged"), ("Findings on clean notes", "clean_findings")]
    bf = m["bare_fields"]
    for title, key in rows:
        sentence = "- " + gap_sentence(title, bf[key], m["rubric run 1"][key], m["rubric run 2"][key])
        if key == "clean_findings":
            sentence += (" Rule (ii) is stated in items, but this metric counts findings, so here the threshold"
                         " of 2 is applied to the findings count.")
        lines.append(sentence)
    lines += ["", f"Failed items: bare_fields {bf['failed']}, rubric run 1 {m['rubric run 1']['failed']}, "
                  f"rubric run 2 {m['rubric run 2']['failed']}.", "",
              "## The original bare run", "",
              f"The first bare prompt named no fields. Only {bare_usable} of {bare_total} items have a usable reply; "
              f"{bare_total - bare_usable} failed after 3 attempts, because the judge used field names outside the eight and the "
              "parser rejects the whole reply. Bare is not scored and has no catch rate. Its usable results stay in results/bare/.", ""]
    return "\n".join(lines)


def build_packet(manifest, by_run):
    lines = ["# Review packet: bare_fields", "",
             "For hand reading. Nothing here is ruled on.", "",
             "## 1. Every finding on a clean item, for all three runs", ""]
    clean = sorted(i for i in manifest if manifest[i]["error_type"] == "clean")
    for item_id in clean:
        lines.append(f"### {item_id} (clean, {manifest[item_id]['persona_id']})")
        lines.append("")
        for label, _ in RUNS:
            lines.append(f"- {label}:")
            lines += finding_lines(by_run[label]["findings"].get(item_id, []))
        lines.append("")
    lines += ["## 2. Planted items where the (field, kind) set differs between bare_fields and rubric run 1", ""]
    bf, r1 = by_run["bare_fields"]["findings"], by_run["rubric run 1"]["findings"]
    differing = [i for i in sorted(manifest) if manifest[i]["error_type"] != "clean"
                 and pair_set(bf.get(i, [])) != pair_set(r1.get(i, []))]
    if not differing:
        lines.append("None.")
    for item_id in differing:
        row = manifest[item_id]
        lines.append(f"### {item_id} ({row['error_type']}, planted field {row['field']}, expected {row['expected_kind']})")
        lines.append("")
        for label, findings in (("bare_fields", bf), ("rubric run 1", r1)):
            lines.append(f"- {label}:")
            lines += finding_lines(findings.get(item_id, []))
        lines.append("")
    return "\n".join(lines), differing


def main():
    manifest = load_manifest()
    by_run = {}
    for label, name in RUNS:
        findings = load_findings(name)
        by_run[label] = {"findings": findings, "metrics": metrics(manifest, load_scores(name), findings)}
    r1, r2 = by_run["rubric run 1"]["findings"], by_run["rubric run 2"]["findings"]
    by_run["noise"] = sum(1 for i in manifest if pair_set(r1.get(i, [])) != pair_set(r2.get(i, [])))
    bare_usable = len(list((RESULTS / "bare").glob("*.json")))
    comparison = build_comparison(manifest, by_run, bare_usable, len(manifest))
    packet, differing = build_packet(manifest, by_run)
    (RESULTS / "bare_vs_rubric.md").write_text(comparison, encoding="utf-8")
    (RESULTS / "review_packet_bare_fields.md").write_text(packet, encoding="utf-8")
    print(comparison)
    print("packet: planted items differing between bare_fields and rubric run 1:", ", ".join(differing) or "none")


if __name__ == "__main__":
    main()
