"""Step 23: cost per interview and the free trimming replay.

Two modes:
  py cost_replay\\cost_report.py --run-judge   makes the 7 real judge calls (sub-step C) and saves them.
  py cost_replay\\cost_report.py               makes zero model calls; it reads the saved runs and the saved
                                               judge results and writes the three results files.

Inputs are only read: runs\\, data\\ and error_injection\\ are never written. The patient simulator is the
test harness, not the product, so its tokens are left out on purpose.
"""

import csv
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
SRC = ROOT / "src"
RUNS = ROOT / "runs"
RESULTS = HERE / "results"
BATCH_PATH = RUNS / "sim_batch.jsonl"
PRICING_PATH = HERE / "pricing.json"
JUDGE_NOTES_PATH = RESULTS / "judge_real_notes.json"
JUDGE_RETRY_LOG = RESULTS / "judge_real_retries.jsonl"
COST_CSV = RESULTS / "cost_per_interview.csv"
TRIM_CSV = RESULTS / "trimming_replay.csv"
SUMMARY_MD = RESULTS / "cost_summary.md"

sys.path.insert(0, str(SRC))

COST_COLUMNS = ["persona_id", "turns", "retries", "interviewer_in", "interviewer_out", "interviewer_usd",
                "judge_in", "judge_out", "judge_usd", "total_usd"]
TRIM_COLUMNS = ["persona_id", "turns", "trimmed_tokens", "full_tokens", "saved_pct"]
USD_COLUMNS = {"interviewer_usd", "judge_usd", "total_usd"}


# ---------- loading ----------

def load_pricing(path=PRICING_PATH):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def load_runs(batch_path=BATCH_PATH, runs_folder=RUNS):
    """Return one dict per line of sim_batch.jsonl: {"persona_id", "interview_file", "record"}.
    Only the files named in the batch are read, so stray interview files are ignored."""
    runs = []
    with open(batch_path, encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            entry = json.loads(line)
            with open(Path(runs_folder) / entry["interview_file"], encoding="utf-8") as g:
                record = json.load(g)
            runs.append({"persona_id": entry["persona_id"], "interview_file": entry["interview_file"], "record": record})
    return runs


# ---------- money ----------

def price_tokens(input_tokens, output_tokens, price):
    """Dollars for a token count. price holds USD per 1 million tokens: {"input": x, "output": y}.
    Cached input is billed as full input on purpose, so the result is an upper bound."""
    return (input_tokens * price["input"] + output_tokens * price["output"]) / 1_000_000


def cost_of_run(record, price):
    """Interviewer cost of one saved interview. usage_total already includes every retried attempt,
    because call_with_retry adds each attempt's usage before it checks the reply."""
    usage = record["usage_total"]
    tokens_in = usage["input_tokens"]
    tokens_out = usage["output_tokens"]
    return {
        "turns": len(record["turns"]),
        "retries": record["retries_total"],
        "interviewer_in": tokens_in,
        "interviewer_out": tokens_out,
        "interviewer_usd": price_tokens(tokens_in, tokens_out, price),
    }


def judge_cost(judge_result, price):
    usage = judge_result["usage"]
    return {
        "judge_in": usage["input_tokens"],
        "judge_out": usage["output_tokens"],
        "judge_usd": price_tokens(usage["input_tokens"], usage["output_tokens"], price),
    }


def build_cost_rows(runs, judge_by_persona, pricing):
    rows = []
    for run in runs:
        row = {"persona_id": run["persona_id"]}
        row.update(cost_of_run(run["record"], pricing["interviewer"]))
        row.update(judge_cost(judge_by_persona[run["persona_id"]], pricing["judge"]))
        row["total_usd"] = row["interviewer_usd"] + row["judge_usd"]
        rows.append(row)
    return rows


def summarize(rows, columns):
    """Return three extra rows (mean, min, max) over the numeric columns; the first column holds the label."""
    label = columns[0]
    numeric = columns[1:]
    out = []
    for name, fn in (("mean", lambda xs: sum(xs) / len(xs)), ("min", min), ("max", max)):
        row = {label: name}
        for col in numeric:
            row[col] = fn([r[col] for r in rows])
        out.append(row)
    return out


# ---------- trimming replay ----------

def seen_at_turn(transcript, turn):
    """The transcript the interviewer had on a turn (turns count from 1): the greeting, then each patient
    message and question, ending with that turn's patient message. Turn k ends at index 2k - 1."""
    seen = transcript[:2 * turn]
    if not seen or seen[-1]["role"] != "patient":
        raise ValueError("turn " + str(turn) + " does not end on a patient message")
    return seen


def talk_lines(items):
    """The same "Role: text" lines that build_turn_message writes."""
    return [item["role"].capitalize() + ": " + item["text"] for item in items]


def transcript_portions(seen, trim, marker):
    """Return (trimmed_text, full_text) for one turn: the conversation part of the message under the real
    trimming rule (with its omitted marker when something was dropped) and the untrimmed version."""
    trimmed = trim(seen)
    lead = [marker] if len(trimmed) < len(seen) else []
    return "\n".join(lead + talk_lines(trimmed)), "\n".join(talk_lines(seen))


def trimming_replay_of_run(record, count_tokens, trim, marker):
    """Total conversation tokens over every interviewer turn of one run, trimmed versus full."""
    trimmed_total = 0
    full_total = 0
    turns = len(record["turns"])
    for turn in range(1, turns + 1):
        trimmed_text, full_text = transcript_portions(seen_at_turn(record["transcript"], turn), trim, marker)
        trimmed_total += count_tokens(trimmed_text)
        full_total += count_tokens(full_text)
    return {"turns": turns, "trimmed_tokens": trimmed_total, "full_tokens": full_total,
            "saved_pct": saved_pct(trimmed_total, full_total)}


def saved_pct(trimmed, full):
    """Percent of the full count that trimming saves. None when there was nothing to send."""
    if full == 0:
        return None
    return 100.0 * (full - trimmed) / full


def gap_pct(estimate, logged):
    """How far the estimate is from the logged count, as a percent of the logged count (negative = under)."""
    return 100.0 * (estimate - logged) / logged


def make_token_counter():
    import tiktoken
    encoding = tiktoken.get_encoding("o200k_base")
    return lambda text: len(encoding.encode(text))


def prompt_size_check(record, count_tokens):
    """Sanity check of the tiktoken estimate against the real logged input tokens.
    Turn 1 is exact: the note is empty then, so system prompt plus build_turn_message can be rebuilt.
    Later turns cannot be rebuilt, because the per turn note was not saved; they are left out."""
    from interview import build_turn_message
    from prompts import SYSTEM_PROMPT
    from schema import IntakeNote
    if not record["turns"]:
        return None
    message = build_turn_message(IntakeNote(), seen_at_turn(record["transcript"], 1))
    estimate = count_tokens(SYSTEM_PROMPT) + count_tokens(message)
    logged = record["turns"][0]["usage"]["input_tokens"]
    return {"estimate": estimate, "logged": logged, "gap_pct": gap_pct(estimate, logged)}


# ---------- judge (sub-step C, the only model calls) ----------

def make_recorder(inner):
    """Wrap a judge call function. Every attempt's tokens and raw reply are kept in .calls."""
    calls = []

    def recording_call(prompt, user_input, model):
        text, usage = inner(prompt, user_input, model)
        calls.append({"usage": dict(usage), "reply": text})
        return text, usage

    recording_call.calls = calls
    return recording_call


def run_judge_real(runs):
    import os
    from dotenv import load_dotenv
    from judge import judge_note, call_judge_live, check_models_differ, DEFAULT_PROMPT
    from schema import IntakeNote
    load_dotenv(ROOT / ".env")
    judge_model = os.environ.get("JUDGE_MODEL")
    check_models_differ(judge_model, os.environ.get("INTERVIEWER_MODEL"))
    RESULTS.mkdir(parents=True, exist_ok=True)
    JUDGE_RETRY_LOG.touch()
    out = []
    for run in runs:
        record = run["record"]
        recorder = make_recorder(call_judge_live)
        note = IntakeNote.model_validate(record["note"])
        result = judge_note(record["transcript"], note, judge_model, call=recorder,
                            prompt_name=DEFAULT_PROMPT, log_path=JUDGE_RETRY_LOG)
        out.append({
            "persona_id": run["persona_id"],
            "interview_file": run["interview_file"],
            "judge_model": judge_model,
            "prompt": DEFAULT_PROMPT,
            "findings": result["findings"],
            "usage": result["usage"],
            "attempts": result["attempts"],
            "retries": result["retries"],
            "calls": recorder.calls,
        })
        print(run["persona_id"], "attempts", result["attempts"], "findings", len(result["findings"]))
    with open(JUDGE_NOTES_PATH, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)


def load_judge_results(path=JUDGE_NOTES_PATH):
    with open(path, encoding="utf-8") as f:
        return {item["persona_id"]: item for item in json.load(f)}


# ---------- writing ----------

def format_cell(col, value):
    if value is None:
        return "n/a"
    if col in USD_COLUMNS:
        return format(value, ".6f")
    if isinstance(value, float):
        return format(value, ".1f")
    return str(value)


def write_csv(path, columns, rows):
    with open(path, "w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(columns)
        for row in rows:
            writer.writerow([format_cell(c, row[c]) for c in columns])


def markdown_table(columns, rows):
    lines = ["| " + " | ".join(columns) + " |", "|" + "---|" * len(columns)]
    for row in rows:
        lines.append("| " + " | ".join(format_cell(c, row[c]) for c in columns) + " |")
    return "\n".join(lines)


def write_summary(path, pricing, cost_rows, trim_rows, checks, pooled):
    interviewer = pricing["interviewer"]
    judge = pricing["judge"]
    check_lines = []
    for persona_id, check in checks:
        if check is None:
            check_lines.append("- " + persona_id + ": no interviewer call, nothing to check.")
        else:
            check_lines.append("- " + persona_id + ": estimate " + str(check["estimate"]) + ", logged " + str(check["logged"])
                               + ", gap " + format(check["gap_pct"], ".1f") + "%.")
    text = f"""# Step 23: cost per interview and trimming replay

## What this is

This page shows what each of the 7 simulated interviews cost to run, and how many tokens the transcript trimming rule saved.

**Interviewer cost.** It comes from the token counts the interviewer saved in each run file (`usage_total`). Those counts include every retried attempt; no run had a retry.

**Judge cost.** It comes from one real call of the judge (prompt "rubric") on each run's final note, made in this step and saved to `judge_real_notes.json`.

**Not counted.** The patient simulator is the test harness, not the product, so its tokens are left out.

**Prices.** USD per 1 million tokens, from `pricing.json` (confirmed {pricing["confirmed_on"]}, source: {pricing["source"]}):
- Interviewer {interviewer["model"]}: input {interviewer["input"]}, output {interviewer["output"]}.
- Judge {judge["model"]}: input {judge["input"]}, output {judge["output"]}.

Cached input discounts are ignored, so every dollar figure is an upper bound.

## Cost per interview

{markdown_table(COST_COLUMNS, cost_rows)}

## Trimming replay

On each turn the interviewer saw the first patient message plus the last 6 transcript items, with a short "earlier messages omitted" line when anything was dropped.

For every turn of every run, this replay counts the tokens of that conversation part, then the tokens of the full conversation up to the same turn, and totals both per run. Counts are tiktoken o200k_base estimates. No model was called.

{markdown_table(TRIM_COLUMNS, trim_rows)}

All runs pooled: trimmed {pooled["trimmed_tokens"]}, full {pooled["full_tokens"]}, saved {format_cell("saved_pct", pooled["saved_pct"])}%. p5_redflag had no interviewer turn, so its saved_pct is n/a.

**Exact prompts cannot be rebuilt.** The note state on each turn was not saved; only the final note was. So the full prompt (answered fields and next_fields hints) cannot be rebuilt for turn 2 onward, and the replay compares the conversation part only. That part is the only piece trimming changes, but the percent saved on the whole prompt is smaller than the percent above.

**Sanity check of the estimate.** On turn 1 the note is empty, so that prompt can be rebuilt exactly (system prompt plus turn message). The gap is the tiktoken estimate against the logged real input tokens, as a percent of the logged count:
{chr(10).join(check_lines)}

A gap that stays the same size on every run points to the fixed wrapping the API adds around each message, not to a tokenizer mismatch.

## Limits

- The patients are simulated, so the conversation lengths may not match real patients.
- Prices ignore cached input discounts, so every cost is an upper bound.
- tiktoken o200k_base is an estimate of the tokenizer, not the billed count.
- The patient simulator is excluded; it is the test harness, not the product.
- p5_redflag ends early on a red flag before any interviewer call, so it is cheap by design and pulls the mean and min down.
- The judge figure is one judge call per note on these 7 notes; another call could return a different reply length.
- The trimming replay covers the conversation part only, because the per turn note state was not saved.
"""
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def main():
    runs = load_runs()
    if "--run-judge" in sys.argv:
        run_judge_real(runs)
        return
    pricing = load_pricing()
    judge_by_persona = load_judge_results()
    cost_rows = build_cost_rows(runs, judge_by_persona, pricing)
    write_csv(COST_CSV, COST_COLUMNS, cost_rows + summarize(cost_rows, COST_COLUMNS))

    from interview import trim_transcript, TRIM_MARKER
    count_tokens = make_token_counter()
    trim_rows = []
    checks = []
    for run in runs:
        row = {"persona_id": run["persona_id"]}
        row.update(trimming_replay_of_run(run["record"], count_tokens, trim_transcript, TRIM_MARKER))
        trim_rows.append(row)
        checks.append((run["persona_id"], prompt_size_check(run["record"], count_tokens)))
    write_csv(TRIM_CSV, TRIM_COLUMNS, trim_rows)
    trimmed_all = sum(r["trimmed_tokens"] for r in trim_rows)
    full_all = sum(r["full_tokens"] for r in trim_rows)
    pooled = {"trimmed_tokens": trimmed_all, "full_tokens": full_all, "saved_pct": saved_pct(trimmed_all, full_all)}
    write_summary(SUMMARY_MD, pricing, cost_rows + summarize(cost_rows, COST_COLUMNS), trim_rows, checks, pooled)
    print("wrote", COST_CSV.name, TRIM_CSV.name, SUMMARY_MD.name)


if __name__ == "__main__":
    main()
