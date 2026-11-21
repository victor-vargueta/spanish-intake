"""Step 19b: build the frozen item set for the judge experiment.

For each of the 7 Step 21 runs listed in runs/sim_batch.jsonl, make up to 5 variants
(drop, flip_negation, invent, change_value, clean) using one seeded generator.

Writes:
- error_injection/items/item_NNN.json   one file per item: item_id, source_run, transcript, note
                                        (no error labels in here; this is what the judge runner reads)
- error_injection/manifest.csv          the answer key: what was planted where. NEVER sent to the judge.
- error_injection/skips.csv             which error types could not be made on which note, and why

Run from the repo root:   py error_injection\build_items.py
It refuses to run if items already exist, so the frozen set is never rebuilt by accident.
Zero model calls.
"""

import csv
import json
import os
import random
import sys

from inject import INJECTORS, IntakeNote

HERE = os.path.dirname(os.path.abspath(__file__))
RUNS = os.path.join(HERE, "..", "runs")
SIM_MANIFEST = os.path.join(RUNS, "sim_batch.jsonl")
ITEMS_DIR = os.path.join(HERE, "items")
MANIFEST_PATH = os.path.join(HERE, "manifest.csv")
SKIPS_PATH = os.path.join(HERE, "skips.csv")
SEED = 42

MANIFEST_COLUMNS = ["item_id", "source_run", "persona_id", "error_type", "field", "expected_kind",
                    "original_value", "new_value", "direction", "rule"]


def load_sources():
    """Return (interview_file, persona_id, record) for each Step 21 run, sorted by file name."""
    with open(SIM_MANIFEST, encoding="utf-8") as f:
        lines = [json.loads(line) for line in f if line.strip()]
    sources = []
    for line in sorted(lines, key=lambda m: m["interview_file"]):
        with open(os.path.join(RUNS, line["interview_file"]), encoding="utf-8") as f:
            sources.append((line["interview_file"], line["persona_id"], json.load(f)))
    return sources


def main():
    # Safety: the item set is frozen once built. Delete the folder by hand if you truly want to rebuild.
    if os.path.isdir(ITEMS_DIR) and os.listdir(ITEMS_DIR):
        print("items already exist in " + ITEMS_DIR + "; refusing to rebuild the frozen set.", file=sys.stderr)
        return 2
    os.makedirs(ITEMS_DIR, exist_ok=True)

    rng = random.Random(SEED)  # one generator for the whole build, so the set is reproducible
    manifest_rows = []
    skip_rows = []
    used_terms = []    # Spanish terms already planted by earlier invent items
    invent_rows = []   # for the console table at the end
    repeats = []       # invent items that had to reuse a term
    counter = 0

    for source_run, persona_id, record in load_sources():
        transcript = record["transcript"]
        note = record["note"]
        for error_type, injector in INJECTORS:
            skip_log = []
            if error_type == "invent":
                # Steer invent away from terms used on earlier notes, for more variety.
                result = injector(note, transcript, rng, skip_log, avoid_terms=used_terms)
            else:
                result = injector(note, transcript, rng, skip_log)
            if result is None:
                skip_rows.append({"source_run": source_run, "persona_id": persona_id,
                                  "error_type": error_type, "reason": skip_log[0]["reason"]})
                continue
            new_note, info = result
            IntakeNote.model_validate(new_note)  # double check: never save a broken note
            counter += 1
            item_id = "item_%03d" % counter  # neutral id: says nothing about the planted error
            if error_type == "invent":
                term = info.pop("term")  # tracked here, not written to the manifest
                if term in used_terms:
                    repeats.append(item_id + " reused '" + term + "' (no unused term was left for this note)")
                used_terms.append(term)
                invent_rows.append((item_id, persona_id, info["field"], term, info["rule"]))
            item = {"item_id": item_id, "source_run": source_run, "transcript": transcript, "note": new_note}
            with open(os.path.join(ITEMS_DIR, item_id + ".json"), "w", encoding="utf-8") as f:
                json.dump(item, f, ensure_ascii=False, indent=2)
            manifest_rows.append({"item_id": item_id, "source_run": source_run, "persona_id": persona_id, **info})

    with open(MANIFEST_PATH, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=MANIFEST_COLUMNS)
        writer.writeheader()
        writer.writerows(manifest_rows)
    with open(SKIPS_PATH, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["source_run", "persona_id", "error_type", "reason"])
        writer.writeheader()
        writer.writerows(skip_rows)

    # Summary for the console.
    print("items written:", len(manifest_rows), "to", ITEMS_DIR)
    print("count per error type:")
    for error_type, _ in INJECTORS:
        print("  %-14s %d" % (error_type, sum(1 for row in manifest_rows if row["error_type"] == error_type)))
    print("skips:", len(skip_rows))
    for row in skip_rows:
        print("  %s (%s) %s: %s" % (row["persona_id"], row["source_run"], row["error_type"], row["reason"]))
    print("invent items:")
    print("  %-9s %-14s %-20s %-18s %s" % ("item_id", "persona", "field", "term", "rule"))
    for row in invent_rows:
        print("  %-9s %-14s %-20s %-18s %s" % row)
    print("invent term repeats:", len(repeats))
    for line in repeats:
        print("  " + line)
    return 0


if __name__ == "__main__":
    sys.exit(main())
