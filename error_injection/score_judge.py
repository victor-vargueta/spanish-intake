"""Step 20: score the judge results against the answer key. Makes no model calls.

Reads (never writes):
- error_injection/manifest.csv                 the answer key, one row per item
- error_injection/results/<prompt>/*.json      what the judge returned for each item

Run from anywhere:
  py error_injection\\score_judge.py                 default prompt "rubric"
  py error_injection\\score_judge.py --prompt bare   score another prompt's results
  py error_injection\\score_judge.py --tag run2      score results/rubric_run2/ into rubric_run2_scores.csv and rubric_run2_summary.md
"""

import argparse
import csv
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
sys.path.insert(0, str(REPO / "src"))

from judge import FIELD_NAMES, normalize  # noqa: E402  (reused from judge.py, not copied)

MANIFEST_PATH = HERE / "manifest.csv"
RESULTS_ROOT = HERE / "results"
ITEMS_DIR = HERE / "items"
ERROR_TYPES = ("drop", "invent", "change_value", "flip_negation")
DIRECTIONS = ("stated_to_denied", "denied_to_stated")
SENSITIVITY_PERSONA = "p5_redflag"  # its runs share 4 baseline findings, so the summary also shows numbers without it
CSV_COLUMNS = [
    "item_id", "persona_id", "error_type", "direction", "planted_field", "expected_kind",
    "n_findings", "findings",
    "caught_field", "caught_exact", "kinds_on_field", "kind_confusion", "n_off_target",
    "control_id", "catch_label", "ambiguity_type", "off_target_labels", "n_off_target_baseline", "n_off_target_new",
    "false_positive",
    "sec_dropped_quote_found_true", "sec_dropped_quote_found_false",
    "sec_invented_quote_found_true", "sec_invented_quote_found_false",
    "sec_invented_quote_absent_from_patient_lines",
]


class JoinError(Exception):
    pass


def run_name(prompt, tag=None):
    """Name of one judge run. No tag: the prompt alone ("rubric"), so old names are unchanged.
    With a tag: prompt, underscore, tag ("rubric" + "run2" -> "rubric_run2"). A tag is letters and digits only."""
    if tag is None:
        return prompt
    if not re.fullmatch(r"[A-Za-z0-9]+", tag):
        raise ValueError("tag must be letters and digits only: " + repr(tag))
    return prompt + "_" + tag


def output_paths(name, results_root=RESULTS_ROOT):
    """(results folder, scores csv, summary md) for one run name."""
    return results_root / name, results_root / f"{name}_scores.csv", results_root / f"{name}_summary.md"


def canonical_field(name):
    """Fold case and treat spaces like underscores: 'Red Flags' -> 'red_flags'."""
    return "_".join(name.strip().lower().split())


def load_manifest(path):
    """Return {item_id: row dict} from manifest.csv."""
    with open(path, encoding="utf-8", newline="") as f:
        return {row["item_id"]: row for row in csv.DictReader(f)}


def load_results(results_dir):
    """Return {item_id: result dict} from every .json file in results_dir."""
    results = {}
    for path in sorted(Path(results_dir).glob("*.json")):
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        results[data["item_id"]] = data
    return results


def normalize_findings(results):
    """Fix field-name case and spaces in place. Return (changes, bad).
    changes: list of (item_id, old name, new name) for names that had to be folded.
    bad: list of (item_id, name) for names that are not one of the 8 fields even after folding."""
    changes, bad = [], []
    for item_id, result in results.items():
        for finding in result["findings"]:
            old = finding["field"]
            new = canonical_field(old)
            if new not in FIELD_NAMES:
                bad.append((item_id, old))
            elif new != old:
                finding["field"] = new
                changes.append((item_id, old, new))
    return changes, bad


def join(manifest, results):
    """Pair each manifest row with its result. Raise JoinError listing every problem found."""
    missing_result = sorted(set(manifest) - set(results))
    missing_manifest = sorted(set(results) - set(manifest))
    changes, bad = normalize_findings(results)
    problems = []
    if missing_result:
        problems.append("manifest items with no result file: " + ", ".join(missing_result))
    if missing_manifest:
        problems.append("result files with no manifest row: " + ", ".join(missing_manifest))
    if bad:
        problems.append("unknown field names: " + ", ".join(f"{i} ({name!r})" for i, name in bad))
    if problems:
        raise JoinError("\n".join(problems))
    joined = [{"row": manifest[item_id], "result": results[item_id]} for item_id in sorted(manifest)]
    return joined, changes


def finding_pairs(result):
    """The judge's findings as a list of (field, kind) pairs; [] when it found nothing."""
    return [(f["field"], f["kind"]) for f in result["findings"]]


def load_transcripts(items_dir, item_ids):
    """Return {item_id: transcript} read from items/<item_id>.json (read only)."""
    transcripts = {}
    for item_id in item_ids:
        with open(Path(items_dir) / (item_id + ".json"), encoding="utf-8") as f:
            transcripts[item_id] = json.load(f)["transcript"]
    return transcripts


def in_patient_lines(quote, transcript):
    """True if the quote appears in the patient's lines, using judge.py's normalize
    (lowercase, no accents, spaces collapsed) on both sides, the same way judge.py checks dropped quotes."""
    patient = " ".join(line["text"] for line in transcript if line["role"] == "patient")
    return normalize(quote) in normalize(patient)


def score_item(row, result, transcript):
    """Score one item. Returns one dict with every CSV column filled in (blank where it does not apply)."""
    findings = result["findings"]
    planted = row["field"]
    clean = row["error_type"] == "clean"
    score = {key: "" for key in CSV_COLUMNS}
    score.update({
        "item_id": row["item_id"], "persona_id": row["persona_id"], "error_type": row["error_type"],
        "direction": row["direction"], "planted_field": planted, "expected_kind": row["expected_kind"],
        "n_findings": len(findings),
        "findings": "; ".join(f["field"] + ":" + f["kind"] for f in findings),
    })
    if clean:
        score["false_positive"] = len(findings) > 0
    else:
        on_field = [f for f in findings if f["field"] == planted]
        score["caught_field"] = len(on_field) > 0
        score["caught_exact"] = any(f["kind"] == row["expected_kind"] for f in on_field)
        score["kinds_on_field"] = ";".join(f["kind"] for f in on_field)
        score["kind_confusion"] = any(f["kind"] != row["expected_kind"] for f in on_field)
        score["n_off_target"] = len(findings) - len(on_field)
    for kind in ("dropped", "invented"):
        of_kind = [f for f in findings if f["kind"] == kind]
        score[f"sec_{kind}_quote_found_true"] = sum(1 for f in of_kind if f["quote_found"])
        score[f"sec_{kind}_quote_found_false"] = sum(1 for f in of_kind if not f["quote_found"])
    score["sec_invented_quote_absent_from_patient_lines"] = sum(
        1 for f in findings if f["kind"] == "invented" and not in_patient_lines(f["quote"], transcript))
    return score


def find_controls(rows):
    """Return {source_run: item_id of its clean control}. Raise JoinError if a source_run has
    zero or several clean items, because then 'the clean control' would not be well defined."""
    controls, problems = {}, []
    for row in rows:
        if row["error_type"] == "clean":
            if row["source_run"] in controls:
                problems.append("two clean items for " + row["source_run"])
            controls[row["source_run"]] = row["item_id"]
    for row in rows:
        if row["error_type"] != "clean" and row["source_run"] not in controls:
            problems.append(row["item_id"] + " has no clean control (" + row["source_run"] + ")")
    if problems:
        raise JoinError("\n".join(problems))
    return controls


def compare_to_control(row, findings, control_findings):
    """Label a corrupted item against its clean control.
    Off-target finding: 'baseline' if the control has the same (field, kind) pair, else 'new'.
    Catch: 'ambiguous' if the control already had any finding on the planted field, else 'clean catch'.
    A missed item gets catch_label ''."""
    planted = row["field"]
    control_pairs = {(f["field"], f["kind"]) for f in control_findings}
    labels = []
    for f in findings:
        if f["field"] != planted:
            labels.append((f["field"], f["kind"], "baseline" if (f["field"], f["kind"]) in control_pairs else "new"))
    caught_kinds = {f["kind"] for f in findings if f["field"] == planted}
    control_kinds = {f["kind"] for f in control_findings if f["field"] == planted}
    if not caught_kinds:
        catch_label, ambiguity_type = "", ""
    elif not control_kinds:
        catch_label, ambiguity_type = "clean catch", ""
    elif caught_kinds & control_kinds:
        catch_label, ambiguity_type = "ambiguous", "same_kind"
    else:
        catch_label, ambiguity_type = "ambiguous", "different_kind"
    return {
        "off_target_labels": "; ".join(f"{field}:{kind}={label}" for field, kind, label in labels),
        "n_off_target_baseline": sum(1 for *_, label in labels if label == "baseline"),
        "n_off_target_new": sum(1 for *_, label in labels if label == "new"),
        "catch_label": catch_label,
        "ambiguity_type": ambiguity_type,
    }


def score_all(joined, transcripts):
    """Score every joined item, then add the comparison with its clean control (same source_run)."""
    controls = find_controls([e["row"] for e in joined])
    findings_by_id = {e["row"]["item_id"]: e["result"]["findings"] for e in joined}
    scores = []
    for e in joined:
        row = e["row"]
        score = score_item(row, e["result"], transcripts[row["item_id"]])
        if row["error_type"] != "clean":
            control_id = controls[row["source_run"]]
            score["control_id"] = control_id
            score.update(compare_to_control(row, e["result"]["findings"], findings_by_id[control_id]))
        scores.append(score)
    return scores


def k_of_n(scores, key):
    return f"{sum(1 for s in scores if s[key])} of {len(scores)}"


def mean_text(total, n):
    return f"{total} total over {n} items, mean {total / n:.2f}" if n else "no items"


def build_summary(scores, prompt):
    """Return the summary as Markdown text. Counts only: no percentages, no spending numbers."""
    corrupted = [s for s in scores if s["error_type"] != "clean"]
    clean = [s for s in scores if s["error_type"] == "clean"]
    lines = [f"# Judge scores: prompt `{prompt}`", "",
             f"{len(scores)} items: {len(corrupted)} corrupted, {len(clean)} clean controls.", "",
             "## 1. Catch counts by error type", "",
             "| error_type | n | caught_field | caught_exact |", "|---|---|---|---|"]
    for error_type in ERROR_TYPES:
        group = [s for s in corrupted if s["error_type"] == error_type]
        lines.append(f"| {error_type} | {len(group)} | {k_of_n(group, 'caught_field')} | {k_of_n(group, 'caught_exact')} |")
    lines += ["", "## 2. flip_negation by direction", "",
              "| direction | n | caught_field | caught_exact |", "|---|---|---|---|"]
    for direction in DIRECTIONS:
        group = [s for s in corrupted if s["error_type"] == "flip_negation" and s["direction"] == direction]
        lines.append(f"| {direction} | {len(group)} | {k_of_n(group, 'caught_field')} | {k_of_n(group, 'caught_exact')} |")
    def no_p5(group):
        return [s for s in group if s["persona_id"] != SENSITIVITY_PERSONA]

    def clean_rows(group):
        total = sum(s["n_findings"] for s in group)
        return [k_of_n(group, "false_positive"), mean_text(total, len(group))]

    def off_target_rows(corr, cln):
        return [mean_text(sum(s["n_off_target"] for s in corr), len(corr)),
                mean_text(sum(s["n_findings"] for s in cln), len(cln))]

    header = f"| | all items | excluding {SENSITIVITY_PERSONA} |"
    lines += ["", "## 3. Clean controls", "", header, "|---|---|---|"]
    for label, a, b in zip(("clean items with any finding", "findings per clean item"),
                           clean_rows(clean), clean_rows(no_p5(clean))):
        lines.append(f"| {label} | {a} | {b} |")
    lines += ["", "## 4. Off-target findings", "",
              "Corrupted: findings on any field other than the planted one. "
              "Clean: every finding counts (there is no planted field).", "", header, "|---|---|---|"]
    for label, a, b in zip(("per corrupted item", "per clean item"),
                           off_target_rows(corrupted, clean), off_target_rows(no_p5(corrupted), no_p5(clean))):
        lines.append(f"| {label} | {a} | {b} |")
    lines += ["", "## 5. Secondary: quote checks (all items, all findings)", "",
              "| row (secondary) | count |", "|---|---|"]
    for kind in ("dropped", "invented"):
        for flag in ("true", "false"):
            total = sum(s[f"sec_{kind}_quote_found_{flag}"] for s in scores)
            lines.append(f"| {kind}: quote_found {flag} | {total} |")
    n_invented = sum(s["sec_invented_quote_found_true"] + s["sec_invented_quote_found_false"] for s in scores)
    absent = sum(s["sec_invented_quote_absent_from_patient_lines"] for s in scores)
    lines += [f"| not informative (note values are English, patient lines are Spanish); do not cite | {absent} of {n_invented} |",
              "", "## 6. Baseline noise and ambiguous catches", "",
              "Each corrupted item is compared with the clean control from the same source run. "
              "An off-target finding is 'baseline' if the control has the same (field, kind) pair, otherwise 'new'. "
              "A catch is 'ambiguous' if the control already had a finding on the planted field: "
              "'same kind' when the control has a kind the judge also gave on the planted field, "
              "'different kind' when the control's kinds there are all different.", "",
              "| error_type | caught_field | clean catch | ambiguous same kind | ambiguous different kind "
              "| off-target baseline | off-target new |",
              "|---|---|---|---|---|---|---|"]

    def count_and_ids(group, ambiguity_type):
        ids = [s["item_id"] for s in group if s["ambiguity_type"] == ambiguity_type]
        return f"{len(ids)} ({', '.join(ids)})" if ids else "0"

    for error_type in ERROR_TYPES:
        group = [s for s in corrupted if s["error_type"] == error_type]
        lines.append(f"| {error_type} | {k_of_n(group, 'caught_field')} "
                     f"| {sum(1 for s in group if s['catch_label'] == 'clean catch')} "
                     f"| {count_and_ids(group, 'same_kind')} | {count_and_ids(group, 'different_kind')} "
                     f"| {sum(s['n_off_target_baseline'] for s in group)} "
                     f"| {sum(s['n_off_target_new'] for s in group)} |")
    lines += ["", "## 7. Kind confusion on the planted field", "",
              "Items where the judge gave at least one kind other than the expected kind on the planted field "
              "(for example invented and dropped on the same field).", "",
              "| error_type | kind confusion | items |", "|---|---|---|"]
    for error_type in ERROR_TYPES:
        group = [s for s in corrupted if s["error_type"] == error_type]
        ids = [s["item_id"] for s in group if s["kind_confusion"]]
        lines.append(f"| {error_type} | {k_of_n(group, 'kind_confusion')} | {', '.join(ids) or '-'} |")
    lines += ["", "## 8. Sample size", "",
              "The sample is small (5 to 7 items per type), so these are counts, not percentages.", ""]
    return "\n".join(lines)


def write_scores_csv(path, scores):
    with open(path, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_COLUMNS)
        writer.writeheader()
        writer.writerows(scores)


def scored_table(scores):
    """Compact per-item lines for eyeballing every row."""
    out = []
    for s in scores:
        if s["error_type"] == "clean":
            detail = f"n_findings={s['n_findings']}"
        else:
            detail = (f"field={s['caught_field']!s:5} exact={s['caught_exact']!s:5} "
                      f"kinds_on_field=[{s['kinds_on_field']}] off_target={s['n_off_target']} "
                      f"(baseline {s['n_off_target_baseline']}, new {s['n_off_target_new']}) {s['catch_label']} {s['ambiguity_type']}")
        out.append(f"{s['item_id']} {s['persona_id']:14} {s['error_type']:13} {detail}")
    return out


def p5_check(scores):
    """Every p5_redflag item with its planted field and its findings."""
    return [f"{s['item_id']} {s['error_type']:13} planted={s['planted_field'] or '-':20} findings: {s['findings'] or '(none)'}"
            for s in scores if s["persona_id"] == "p5_redflag"]


def item_line(entry):
    row = entry["row"]
    cells = [row["item_id"], row["persona_id"], row["error_type"], row["direction"] or "-",
             row["field"] or "-", row["expected_kind"], str(finding_pairs(entry["result"]))]
    return " | ".join(cells)


def main(argv):
    parser = argparse.ArgumentParser(description="Score the judge results (no model calls).")
    parser.add_argument("--prompt", default="rubric", help="results subfolder to score (default rubric)")
    parser.add_argument("--tag", default=None, help="optional run tag: reads results/<prompt>_<tag>/ and writes <prompt>_<tag>_*")
    args = parser.parse_args(argv)
    name = run_name(args.prompt, args.tag)
    results_dir, csv_path, summary_path = output_paths(name)

    manifest = load_manifest(MANIFEST_PATH)
    results = load_results(results_dir)
    try:
        joined, changes = join(manifest, results)
    except JoinError as e:
        print("JOIN FAILED:\n" + str(e), file=sys.stderr)
        return 1

    print(f"joined {len(joined)} items (manifest {len(manifest)}, results {len(results)})")
    if changes:
        print("field names normalized:")
        for item_id, old, new in changes:
            print(f"  {item_id}: {old!r} -> {new!r}")
    else:
        print("field names normalized: none needed")
    print("item_id | persona_id | error_type | direction | planted field | expected_kind | findings (field, kind)")
    for entry in joined:
        print(item_line(entry))

    transcripts = load_transcripts(ITEMS_DIR, [e["row"]["item_id"] for e in joined])
    try:
        scores = score_all(joined, transcripts)
    except JoinError as e:
        print("CONTROL LOOKUP FAILED:\n" + str(e), file=sys.stderr)
        return 1
    write_scores_csv(csv_path, scores)
    summary = build_summary(scores, name)
    summary_path.write_text(summary, encoding="utf-8")

    print("\n" + summary)
    print("## Per-item scores")
    for line in scored_table(scores):
        print(line)
    print("\n## p5_redflag check")
    for line in p5_check(scores):
        print(line)
    print("\n## Demo candidate: p5_redflag drop")
    for s in scores:
        if s["persona_id"] == "p5_redflag" and s["error_type"] == "drop":
            print(f"{s['item_id']}: planted field {s['planted_field']} (expected {s['expected_kind']}); "
                  f"judge returned: {s['findings']}; catch: {s['catch_label']} {s['ambiguity_type']}; off-target: {s['off_target_labels']}")
    print(f"\nwrote {csv_path.relative_to(REPO)} and {summary_path.relative_to(REPO)}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
