"""Read only quote audit: does each note field's evidence_quote appear in a patient message, and in which turn?

Reads (never writes): runs\\sim_batch.jsonl, the 7 interview files it lists, and the live run
runs\\interview_20261129_164231.json. Makes no model calls.
Writes: quote_audit\\results\\quote_audit.csv and quote_audit\\results\\denied_unsure_pairs.md.

Run: py quote_audit\\quote_audit.py
"""

import csv
import json
import re
import sys
import unicodedata
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
RUNS = ROOT / "runs"
RESULTS = HERE / "results"
LIVE_RUN = "interview_20261129_164231.json"
FIELDS = ("chief_complaint", "onset", "location", "severity", "associated_symptoms", "medications", "allergies", "red_flags")
CSV_COLUMNS = ["interview", "field", "status", "quote_in_patient_text", "turn"]


def normalize(text):
    """Strip accents, lowercase, collapse runs of spaces. Trace: "  Pérdida   DE " -> "perdida de"."""
    split = unicodedata.normalize("NFD", text.lower())
    plain = "".join(ch for ch in split if not unicodedata.combining(ch))
    return re.sub(r"\s+", " ", plain).strip()


def patient_turns(transcript):
    """List of (turn, index, text) for patient messages; the first patient message is turn 1.
    The index points into the transcript, so the question just before is transcript[index - 1]."""
    out = []
    for index, item in enumerate(transcript):
        if item["role"] == "patient":
            out.append((len(out) + 1, index, item["text"]))
    return out


def find_quote(quote, transcript):
    """Every patient turn whose text contains the quote after normalizing both sides; [] when none does."""
    needle = normalize(quote)
    return [(turn, index) for turn, index, text in patient_turns(transcript) if needle and needle in normalize(text)]


def audit_record(label, record):
    """One row per field whose status is not not_asked."""
    rows = []
    for field in FIELDS:
        finding = record["note"][field]
        if finding["status"] == "not_asked":
            continue
        hits = find_quote(finding["evidence_quote"] or "", record["transcript"])
        rows.append({
            "interview": label, "field": field, "status": finding["status"],
            "quote": finding["evidence_quote"], "value": finding["value"],
            "quote_in_patient_text": bool(hits),
            "turn": ";".join(str(turn) for turn, _ in hits),
            "hits": hits,
        })
    return rows


def load_interviews(runs=RUNS):
    out = []
    with open(runs / "sim_batch.jsonl", encoding="utf-8") as f:
        for line in f:
            if line.strip():
                entry = json.loads(line)
                out.append((entry["persona_id"], entry["interview_file"]))
    out.append(("live_20261129", LIVE_RUN))
    loaded = []
    for label, name in out:
        with open(runs / name, encoding="utf-8") as f:
            loaded.append((label, name, json.load(f)))
    return loaded


def pairs_markdown(rows_by_interview):
    """Every denied or patient_unsure field, with the question asked right before each patient message holding its quote."""
    all_rows = [r for rows, _ in rows_by_interview for r in rows]
    picked = [(r, rec) for rows, rec in rows_by_interview for r in rows if r["status"] in ("denied", "patient_unsure")]
    found = sum(1 for r in all_rows if r["quote_in_patient_text"])
    lines = ["# Denied and unsure fields: question before the quote", "",
             f"The audit checked {len(all_rows)} answered fields (status not not_asked) across {len(rows_by_interview)} interviews. "
             f"{found} have an evidence_quote that appears in a patient message and {len(all_rows) - found} do not.", "",
             f"This page lists all {len(picked)} fields marked denied or patient_unsure "
             f"({sum(1 for r, _ in picked if r['status'] == 'denied')} denied, "
             f"{sum(1 for r, _ in picked if r['status'] == 'patient_unsure')} patient_unsure). For each one it shows the "
             "quote and the assistant question that came right before the patient message holding it, so a "
             "reader can see whether the quote answers a question about that field. Nothing here is ruled on.", ""]
    current = None
    for r, rec in picked:
        if r["interview"] != current:
            current = r["interview"]
            lines += [f"## {current}", ""]
        lines.append(f"### {r['field']} ({r['status']})")
        lines.append(f"- quote: \"{r['quote']}\"")
        if not r["hits"]:
            lines.append("- not found in any patient message")
        for turn, index in r["hits"]:
            before = rec["transcript"][index - 1]["text"] if index > 0 else "(none)"
            lines.append(f"- turn {turn}, question before: \"{before}\"")
            lines.append(f"- patient message: \"{rec['transcript'][index]['text']}\"")
        lines.append("")
    return "\n".join(lines)


def main():
    RESULTS.mkdir(parents=True, exist_ok=True)
    rows_by_interview = []
    for label, _, record in load_interviews():
        rows_by_interview.append((audit_record(label, record), record))
    with open(RESULTS / "quote_audit.csv", "w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(CSV_COLUMNS)
        for rows, _ in rows_by_interview:
            for r in rows:
                writer.writerow([r["interview"], r["field"], r["status"], r["quote_in_patient_text"], r["turn"]])
    (RESULTS / "denied_unsure_pairs.md").write_text(pairs_markdown(rows_by_interview), encoding="utf-8")
    all_rows = [r for rows, _ in rows_by_interview for r in rows]
    print("fields audited:", len(all_rows), "| quote found:", sum(r["quote_in_patient_text"] for r in all_rows),
          "| not found:", sum(not r["quote_in_patient_text"] for r in all_rows),
          "| found in more than one turn:", sum(len(r["hits"]) > 1 for r in all_rows))
    for r in all_rows:
        if not r["quote_in_patient_text"]:
            print("NOT FOUND:", r["interview"], r["field"], r["status"], repr(r["quote"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
