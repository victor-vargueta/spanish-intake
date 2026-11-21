"""Step 19b: build the frozen item set for the judge experiment.

For each of the 7 Step 21 runs listed in runs/sim_batch.jsonl, make up to 5 variants
(drop, flip_negation, invent, change_value, clean) using one seeded generator.
All variants are built in memory first, then shuffled, then numbered item_001, item_002, ...
so an item id never reveals the persona or the planted error.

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
                    "direction", "rule", "original_value", "new_value"]

# invent alternates its target field from one source note to the next, for a mix of symptoms and medications.
INVENT_FIELD_CYCLE = ("associated_symptoms", "medications")

# Words that must never show up in an item file outside the transcript and note text,
# because they would tell the judge (or a reader) what was planted.
LEAK_WORDS = ("error_type", "expected_kind", "field", "rule", "direction",
              "drop", "flip_negation", "invent", "change_value", "clean")


def load_sources():
    """Return (interview_file, persona_id, record) for each Step 21 run, sorted by file name."""
    with open(SIM_MANIFEST, encoding="utf-8") as f:
        lines = [json.loads(line) for line in f if line.strip()]
    sources = []
    for line in sorted(lines, key=lambda m: m["interview_file"]):
        with open(os.path.join(RUNS, line["interview_file"]), encoding="utf-8") as f:
            sources.append((line["interview_file"], line["persona_id"], json.load(f)))
    return sources


def leak_check(item):
    """Return a list of label words found in an item, outside transcript text and note values/quotes.

    We look at every key, and every string value except the free text the patient and the
    interviewer produced (transcript "text", note "value" and "evidence_quote").
    """
    found = []

    def look(text):
        for word in LEAK_WORDS:
            if word in text.lower():
                found.append(word + " in " + repr(text))

    for key, value in item.items():
        look(key)
        if key == "transcript":
            for line in value:
                for line_key, line_value in line.items():
                    look(line_key)
                    if line_key != "text":
                        look(str(line_value))
        elif key == "note":
            for field_name, finding in value.items():
                look(field_name)
                for finding_key, finding_value in finding.items():
                    look(finding_key)
                    if finding_key == "status":
                        look(str(finding_value))
        else:
            look(str(value))
    return found


def build_variants(sources, rng):
    """Run every injector on every source note. Returns (variants, skip_rows, repeats)."""
    variants = []
    skip_rows = []
    used_terms = []    # Spanish terms already planted by earlier invent items
    repeats = []       # invent items that had to reuse a term
    for index, (source_run, persona_id, record) in enumerate(sources):
        transcript = record["transcript"]
        note = record["note"]
        for error_type, injector in INJECTORS:
            skip_log = []
            if error_type == "invent":
                # Alternate the preferred field by source note, and steer away from terms used before.
                prefer = INVENT_FIELD_CYCLE[index % len(INVENT_FIELD_CYCLE)]
                result = injector(note, transcript, rng, skip_log, avoid_terms=used_terms, prefer_field=prefer)
            else:
                result = injector(note, transcript, rng, skip_log)
            if result is None:
                skip_rows.append({"source_run": source_run, "persona_id": persona_id,
                                  "error_type": error_type, "reason": skip_log[0]["reason"]})
                continue
            new_note, info = result
            IntakeNote.model_validate(new_note)  # double check: never save a broken note
            term = info.pop("term", None)  # only invent sets it; tracked here, not written to the manifest
            if term is not None:
                if term in used_terms:
                    repeats.append(persona_id + " reused '" + term + "' (no unused term was left for this note)")
                used_terms.append(term)
            variants.append({"source_run": source_run, "persona_id": persona_id, "transcript": transcript,
                             "note": new_note, "info": info, "term": term})
    return variants, skip_rows, repeats


def main():
    # Safety: the item set is frozen once built. Delete the folder by hand if you truly want to rebuild.
    if os.path.isdir(ITEMS_DIR) and os.listdir(ITEMS_DIR):
        print("items already exist in " + ITEMS_DIR + "; refusing to rebuild the frozen set.", file=sys.stderr)
        return 2
    os.makedirs(ITEMS_DIR, exist_ok=True)

    rng = random.Random(SEED)  # one generator for the whole build, so the set is reproducible
    variants, skip_rows, repeats = build_variants(load_sources(), rng)

    # Shuffle with the same generator, then number. The id now says nothing about persona or error.
    rng.shuffle(variants)
    manifest_rows = []
    for number, variant in enumerate(variants, start=1):
        variant["item_id"] = "item_%03d" % number
        item = {"item_id": variant["item_id"], "source_run": variant["source_run"],
                "transcript": variant["transcript"], "note": variant["note"]}
        problems = leak_check(item)
        assert not problems, variant["item_id"] + " leaks labels: " + str(problems)
        with open(os.path.join(ITEMS_DIR, variant["item_id"] + ".json"), "w", encoding="utf-8") as f:
            json.dump(item, f, ensure_ascii=False, indent=2)
        manifest_rows.append({"item_id": variant["item_id"], "source_run": variant["source_run"],
                              "persona_id": variant["persona_id"], **variant["info"]})

    # Read every saved file back and check it once more, exactly as the judge runner will see it.
    for row in manifest_rows:
        with open(os.path.join(ITEMS_DIR, row["item_id"] + ".json"), encoding="utf-8") as f:
            saved = json.load(f)
        IntakeNote.model_validate(saved["note"])
        assert not leak_check(saved), row["item_id"] + " leaks labels after saving"

    with open(MANIFEST_PATH, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=MANIFEST_COLUMNS)
        writer.writeheader()
        writer.writerows(manifest_rows)
    with open(SKIPS_PATH, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["source_run", "persona_id", "error_type", "reason"])
        writer.writeheader()
        writer.writerows(skip_rows)

    # Summary for the console.
    print("items written:", len(manifest_rows), "to", ITEMS_DIR, "(leak check passed on every file)")
    print("count per error type:")
    for error_type, _ in INJECTORS:
        print("  %-14s %d" % (error_type, sum(1 for row in manifest_rows if row["error_type"] == error_type)))
    print("skips:", len(skip_rows))
    for row in skip_rows:
        print("  %s (%s) %s: %s" % (row["persona_id"], row["source_run"], row["error_type"], row["reason"]))
    print("invent items:")
    print("  %-9s %-14s %-20s %-18s %s" % ("item_id", "persona", "field", "term", "rule"))
    for variant in sorted(variants, key=lambda v: v["item_id"]):
        if variant["info"]["error_type"] == "invent":
            print("  %-9s %-14s %-20s %-18s %s" % (variant["item_id"], variant["persona_id"],
                                                   variant["info"]["field"], variant["term"], variant["info"]["rule"]))
    print("invent term repeats:", len(repeats))
    for line in repeats:
        print("  " + line)
    return 0


if __name__ == "__main__":
    sys.exit(main())
