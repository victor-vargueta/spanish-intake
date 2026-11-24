"""Step 22: score the interviewer's notes against each persona's hidden truth, with plain code and no model calls.

This file holds the small text helpers that the scorer is built from. The answer key they are used with is
truth_scoring/truth_terms.json, frozen at tag step22-terms-frozen. Standard library only.
"""

import csv
import json
import re
import unicodedata
from pathlib import Path


def clean_text(text):
    """Lowercase, strip accents, turn every run of characters that is not a to z or 0 to 9 into one space,
    and trim the ends. Anything that is not a string (for example None) gives an empty string."""
    if not isinstance(text, str):
        return ""
    lowered = text.lower()
    # NFD splits an accented letter into the plain letter plus a separate accent mark: "o with accent" -> "o" + mark.
    split = unicodedata.normalize("NFD", lowered)
    no_accents = "".join(ch for ch in split if not unicodedata.combining(ch))
    # [^a-z0-9]+ means "one or more characters that are not a to z or 0 to 9"; each such run becomes one space.
    spaced = re.sub(r"[^a-z0-9]+", " ", no_accents)
    return spaced.strip()


def phrase_in(term, text):
    """True only if the cleaned term appears in the cleaned text as whole words.
    Padding both sides with a space means "8" is found in " 8 10 " but not in " 18 10 "."""
    cleaned_term = clean_text(term)
    if cleaned_term == "":
        return False
    return " " + cleaned_term + " " in " " + clean_text(text) + " "


def part_hit(note_value, exact_terms, coarse_terms):
    """Grade one part of a truth fact against a note value: "exact" if any exact term matches,
    otherwise "coarse" if any coarse term matches, otherwise "miss". coarse_terms may be [] or None."""
    if any(phrase_in(term, note_value) for term in exact_terms):
        return "exact"
    if any(phrase_in(term, note_value) for term in (coarse_terms or [])):
        return "coarse"
    return "miss"


NOTE_STATUSES = ("stated", "denied", "patient_unsure", "not_asked")
TRUTH_STATUSES = ("stated", "denied", "patient_unsure")


def remove_ok_phrases(value, ok_phrases):
    """Clean the value, pad it with one space on each end, and replace each ok phrase (cleaned, padded,
    longest first) with a single space. Repeat each replace until nothing changes, so back to back copies
    that share a space ("no fever no fever") are all removed."""
    padded = " " + clean_text(value) + " "
    phrases = sorted({clean_text(p) for p in ok_phrases if clean_text(p)}, key=len, reverse=True)
    for phrase in phrases:
        target = " " + phrase + " "
        while target in padded:
            padded = padded.replace(target, " ")
    return padded


def label_cell(key_entry, note_status, note_value):
    """Label one note field against its truth entry from truth_terms.json.
    Returns {"label": ..., "part_hits": [...], "forbidden_found": [...]}, following the rules in NOTES.md."""
    if note_status not in NOTE_STATUSES:
        raise ValueError("unknown note status: " + repr(note_status))
    truth_status = key_entry["status"]
    if truth_status not in TRUTH_STATUSES:
        raise ValueError("unknown truth status: " + repr(truth_status))
    result = {"label": "", "part_hits": [], "forbidden_found": []}

    # Rule 1: a field the interviewer never asked about is its own label, whatever the truth says.
    if note_status == "not_asked":
        result["label"] = "not_asked"
        return result

    # Rule 3: truth is denied or patient_unsure; only the same status counts.
    if truth_status != "stated":
        result["label"] = "correct" if note_status == truth_status else "wrong_status"
        return result

    # Rule 2a: truth is stated but the note says denied or patient_unsure.
    if note_status != "stated":
        result["label"] = "wrong_status"
        return result

    # Rule 2b: both stated. Forbidden terms first, after removing the negations that cancel them.
    value = note_value or ""
    if key_entry["forbidden"]:
        without_ok = remove_ok_phrases(value, key_entry["forbidden_ok_phrases"])
        found = [term for term in key_entry["forbidden"] if phrase_in(term, without_ok)]
        if found:
            result["label"] = "wrong_value"
            result["forbidden_found"] = found
            return result

    coarse = key_entry["coarse"]
    hits = [part_hit(value, exact, coarse[i] if coarse else None) for i, exact in enumerate(key_entry["parts"])]
    result["part_hits"] = hits
    if all(hit == "exact" for hit in hits):
        result["label"] = "correct"
    elif any(hit != "miss" for hit in hits):
        result["label"] = "partial"
    else:
        result["label"] = "wrong_value"
    return result


FIELDS = ("chief_complaint", "onset", "location", "severity", "associated_symptoms", "medications", "allergies", "red_flags")
CSV_COLUMNS = ["persona_id", "run_file", "field", "truth_status", "truth_value", "note_status", "note_value",
               "note_quote", "label", "part_hits", "forbidden_found"]
LABELS = ("correct", "partial", "wrong_value", "wrong_status", "not_asked")
EXPECTED_PERSONAS = 7
SEPARATE_PERSONA = "p5_redflag"  # its note only has red_flags filled by design, so totals are also shown without it


def blank_if_none(value):
    return "" if value is None else value


def score_run(persona_id, run_path, key, personas_truth):
    """Label the 8 fields of one run's note against that persona's key entries. Returns 8 row dicts in FIELDS order.
    Raises ValueError naming the persona and field if a field is missing from the note or from the key."""
    run_path = Path(run_path)
    note = json.loads(run_path.read_text(encoding="utf-8"))["note"]
    if persona_id not in key:
        raise ValueError(persona_id + ": persona missing from the key")
    if persona_id not in personas_truth:
        raise ValueError(persona_id + ": persona missing from personas.json")
    rows = []
    for field in FIELDS:
        if field not in note:
            raise ValueError(persona_id + "." + field + ": field missing from the note in " + run_path.name)
        if field not in key[persona_id]:
            raise ValueError(persona_id + "." + field + ": field missing from the key")
        finding = note[field]
        entry = key[persona_id][field]
        try:
            result = label_cell(entry, finding["status"], finding.get("value"))
        except ValueError as e:
            raise ValueError(persona_id + "." + field + ": " + str(e)) from e
        rows.append({
            "persona_id": persona_id,
            "run_file": run_path.name,
            "field": field,
            "truth_status": entry["status"],
            "truth_value": blank_if_none(personas_truth[persona_id].get(field, {}).get("value")),
            "note_status": finding["status"],
            "note_value": blank_if_none(finding.get("value")),
            "note_quote": blank_if_none(finding.get("evidence_quote")),
            "label": result["label"],
            "part_hits": "|".join(result["part_hits"]),
            "forbidden_found": "|".join(result["forbidden_found"]),
        })
    return rows


def read_sim_batch(sim_batch_path):
    """Return [(persona_id, interview_file), ...] from sim_batch.jsonl. Only those two keys are used;
    the usage and cost keys on each line are never read into any output."""
    runs = []
    for line in Path(sim_batch_path).read_text(encoding="utf-8").splitlines():
        if line.strip():
            record = json.loads(line)
            runs.append((record["persona_id"], record["interview_file"]))
    ids = [persona_id for persona_id, _ in runs]
    duplicates = sorted({i for i in ids if ids.count(i) > 1})
    if duplicates:
        raise ValueError("sim_batch has a persona more than once: " + ", ".join(duplicates))
    if len(set(ids)) != EXPECTED_PERSONAS:
        raise ValueError("sim_batch must list exactly %d personas, found %d" % (EXPECTED_PERSONAS, len(set(ids))))
    return runs


def score_all(sim_batch_path, runs_dir, key_path, personas_path, out_csv_path):
    """Score every run listed in sim_batch.jsonl (and only those), write one CSV row per persona and field,
    and return the rows sorted by persona_id then FIELDS order."""
    key = json.loads(Path(key_path).read_text(encoding="utf-8"))
    personas = json.loads(Path(personas_path).read_text(encoding="utf-8"))
    personas_truth = {p["id"]: p["truth"] for p in personas}
    rows = []
    for persona_id, interview_file in sorted(read_sim_batch(sim_batch_path)):
        rows.extend(score_run(persona_id, Path(runs_dir) / interview_file, key, personas_truth))
    out_csv_path = Path(out_csv_path)
    out_csv_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_csv_path, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)
    return rows


def summarize_counts(rows):
    """Count each label per persona, plus two totals: "all" and "without_p5_redflag"."""
    counts = {}
    for row in rows:
        groups = [row["persona_id"], "all"]
        if row["persona_id"] != SEPARATE_PERSONA:
            groups.append("without_" + SEPARATE_PERSONA)
        for group in groups:
            counts.setdefault(group, {label: 0 for label in LABELS})
            counts[group][row["label"]] += 1
    return counts


def format_counts(counts):
    """The counts as a plain text table: personas first (sorted), then the two totals."""
    totals = ["all", "without_" + SEPARATE_PERSONA]
    order = sorted(g for g in counts if g not in totals) + [g for g in totals if g in counts]
    width = max(len(g) for g in order) if order else 10
    lines = ["group".ljust(width) + "  " + "  ".join(label.rjust(12) for label in LABELS) + "  " + "total".rjust(5)]
    for group in order:
        cells = [str(counts[group][label]).rjust(12) for label in LABELS]
        lines.append(group.ljust(width) + "  " + "  ".join(cells) + "  " + str(sum(counts[group].values())).rjust(5))
    return "\n".join(lines)


def print_counts(counts):
    print(format_counts(counts))


def main():
    here = Path(__file__).resolve().parent
    root = here.parent
    runs_dir = root / "runs"
    rows = score_all(
        sim_batch_path=runs_dir / "sim_batch.jsonl",
        runs_dir=runs_dir,
        key_path=here / "truth_terms.json",
        personas_path=root / "data" / "personas.json",
        out_csv_path=here / "results" / "truth_cells.csv",
    )
    print("wrote %d rows to %s" % (len(rows), (here / "results" / "truth_cells.csv").relative_to(root)))
    print_counts(summarize_counts(rows))


if __name__ == "__main__":
    main()
