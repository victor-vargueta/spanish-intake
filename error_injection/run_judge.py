"""Step 19c/19d: run the Step 18 judge on every frozen item.

What the judge sees: ONLY the transcript and the note of each item.
This script never opens manifest.csv or skips.csv (the answer key), so no label can reach the judge.

For each item it writes, right after the judge answers:
- error_injection/results/<prompt>/<item_id>.json   item_id, findings (with quote_found), attempts, retries
                                                    exactly as judge_note returned them. No usage or cost.
- runs/step19_judge_usage.jsonl                     one line per item: token usage and est_cost_usd
                                                    (runs/ is gitignored, so spending never lands in the report)

Resumable: an item that already has a result file is skipped, so a crash or Ctrl+C loses nothing.

Run from the repo root:
  py error_injection\run_judge.py --limit 3        smoke test: judge the first 3 items not done yet
  py error_injection\run_judge.py                  every remaining item
  py error_injection\run_judge.py --prompt rubric  choose the judge prompt (default rubric)
  py error_injection\run_judge.py --tag run2       write to results/rubric_run2/ instead, so an earlier run is kept
"""

import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.join(HERE, "..")
sys.path.insert(0, os.path.join(REPO, "src"))

from schema import IntakeNote  # noqa: E402
from judge import judge_note, check_models_differ, JudgeFailed, PROMPTS  # noqa: E402  (Step 18 judge, reused as is)
from score_judge import run_name  # noqa: E402  (one naming rule for both scripts)

ITEMS_DIR = os.path.join(HERE, "items")
RESULTS_ROOT = os.path.join(HERE, "results")
USAGE_LOG = os.path.join(REPO, "runs", "step19_judge_usage.jsonl")
RETRY_LOG = os.path.join(REPO, "runs", "step19_judge_retries.jsonl")


def load_item(path):
    """Read one item file. It holds item_id, source_run, transcript and note, nothing else."""
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def write_json_safely(path, data):
    """Write to a temporary file first, then rename, so a crash never leaves a half-written result
    (a half-written file would otherwise be skipped as 'done' on the next run)."""
    temp_path = path + ".tmp"
    with open(temp_path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(temp_path, path)


def append_usage(line):
    os.makedirs(os.path.dirname(USAGE_LOG), exist_ok=True)
    with open(USAGE_LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps(line, ensure_ascii=False) + "\n")


def main(argv):
    parser = argparse.ArgumentParser(description="Run the judge on the frozen Step 19 items.")
    parser.add_argument("--limit", type=int, default=None, help="judge at most N items that are not done yet")
    parser.add_argument("--prompt", default="rubric", choices=sorted(PROMPTS), help="judge prompt name")
    parser.add_argument("--tag", default=None, help="optional run tag: results go to results/<prompt>_<tag>/")
    args = parser.parse_args(argv)
    name = run_name(args.prompt, args.tag)

    # Load .env lazily (same as judge.py does), then make sure judge and interviewer models differ.
    from dotenv import load_dotenv
    load_dotenv(os.path.join(REPO, ".env"))
    judge_model = os.environ.get("JUDGE_MODEL")
    check_models_differ(judge_model, os.environ.get("INTERVIEWER_MODEL"))

    results_dir = os.path.join(RESULTS_ROOT, name)
    os.makedirs(results_dir, exist_ok=True)

    item_files = sorted(name for name in os.listdir(ITEMS_DIR) if name.endswith(".json"))
    todo = [name for name in item_files if not os.path.exists(os.path.join(results_dir, name))]
    print("items: %d, already judged: %d, to judge now: %d"
          % (len(item_files), len(item_files) - len(todo), len(todo) if args.limit is None else min(len(todo), args.limit)))
    if args.limit is not None:
        todo = todo[:args.limit]

    failed = []
    for name in todo:
        item = load_item(os.path.join(ITEMS_DIR, name))
        item_id = item["item_id"]
        note = IntakeNote.model_validate(item["note"])  # judge_note needs a real IntakeNote object
        try:
            result = judge_note(item["transcript"], note, judge_model, prompt_name=args.prompt, log_path=RETRY_LOG)
        except JudgeFailed as e:
            # No valid judge output after 3 attempts: save no result file (a later run will retry it),
            # but still record the usage so spending is never lost.
            append_usage({"item_id": item_id, "prompt": args.prompt, "tag": args.tag, "judge_model": judge_model,
                          "usage": e.usage, "est_cost_usd": None, "failed": True})
            failed.append(item_id)
            print(item_id, "FAILED: no valid judge reply after 3 attempts")
            continue
        # Result file: exactly what the judge returned, minus usage and cost.
        write_json_safely(os.path.join(results_dir, item_id + ".json"), {
            "item_id": item_id,
            "findings": result["findings"],
            "attempts": result["attempts"],
            "retries": result["retries"],
        })
        append_usage({"item_id": item_id, "prompt": args.prompt, "tag": args.tag, "judge_model": judge_model,
                      "usage": result["usage"], "est_cost_usd": result["est_cost_usd"], "failed": False})
        print(item_id, "findings: %d, attempts: %d" % (len(result["findings"]), result["attempts"]))

    done = len([n for n in os.listdir(results_dir) if n.endswith(".json")])
    print("result files now in %s: %d of %d" % (results_dir, done, len(item_files)))
    if failed:
        print("failed (rerun the script to retry them):", ", ".join(failed))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
