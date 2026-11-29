"""Offline tests for cost_report.py: plain asserts, fake usage with round numbers, no model calls.

Run: py cost_replay\\test_cost_report.py
"""

import json
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from cost_report import (  # noqa: E402
    load_runs, price_tokens, cost_of_run, summarize, build_cost_rows, seen_at_turn,
    transcript_portions, trimming_replay_of_run, saved_pct, gap_pct, make_recorder, COST_COLUMNS,
)

PRICE = {"input": 1.00, "output": 10.00}


def fake_record(turn_usages, retries=0):
    """A saved interview with one patient and one assistant item per turn after the greeting."""
    transcript = [{"role": "assistant", "text": "hola"}]
    for i in range(len(turn_usages)):
        transcript.append({"role": "patient", "text": "p" + str(i + 1)})
        transcript.append({"role": "assistant", "text": "a" + str(i + 1)})
    total_in = sum(u[0] for u in turn_usages)
    total_out = sum(u[1] for u in turn_usages)
    return {
        "turns": [{"turn": i + 1, "usage": {"input_tokens": u[0], "output_tokens": u[1]}} for i, u in enumerate(turn_usages)],
        "usage_total": {"input_tokens": total_in, "output_tokens": total_out, "cached_tokens": 0, "reasoning_tokens": 0},
        "retries_total": retries,
        "transcript": transcript,
    }


def test_price_tokens_round_numbers():
    # 1,000,000 input at $1 plus 100,000 output at $10 = $1 + $1 = $2.
    assert price_tokens(1_000_000, 100_000, PRICE) == 2.0
    assert price_tokens(0, 0, PRICE) == 0.0


def test_cost_of_run_uses_usage_total():
    # Two turns: 1000 + 2000 input, 100 + 200 output. 3000 * 1 + 300 * 10 = 6000 per million = $0.006.
    record = fake_record([(1000, 100), (2000, 200)], retries=1)
    cost = cost_of_run(record, PRICE)
    assert cost["turns"] == 2 and cost["retries"] == 1
    assert cost["interviewer_in"] == 3000 and cost["interviewer_out"] == 300
    assert abs(cost["interviewer_usd"] - 0.006) < 1e-12


def test_cost_of_run_with_no_turns():
    cost = cost_of_run(fake_record([]), PRICE)
    assert cost["turns"] == 0 and cost["interviewer_usd"] == 0.0


def test_build_cost_rows_adds_judge():
    runs = [{"persona_id": "pA", "record": fake_record([(1000, 100)])}]
    judge = {"pA": {"usage": {"input_tokens": 2000, "output_tokens": 0}}}
    pricing = {"interviewer": PRICE, "judge": {"input": 5.00, "output": 20.00}}
    row = build_cost_rows(runs, judge, pricing)[0]
    # Interviewer 1000 * 1 + 100 * 10 = 2000 per million = $0.002. Judge 2000 * 5 = 10000 per million = $0.01.
    assert abs(row["interviewer_usd"] - 0.002) < 1e-12
    assert abs(row["judge_usd"] - 0.01) < 1e-12
    assert abs(row["total_usd"] - 0.012) < 1e-12


def test_summarize_mean_min_max():
    rows = [{c: 0 for c in COST_COLUMNS[1:]} | {"persona_id": "a", "turns": 2, "total_usd": 1.0},
            {c: 0 for c in COST_COLUMNS[1:]} | {"persona_id": "b", "turns": 4, "total_usd": 3.0}]
    mean, low, high = summarize(rows, COST_COLUMNS)
    assert mean["persona_id"] == "mean" and mean["turns"] == 3 and mean["total_usd"] == 2.0
    assert low["persona_id"] == "min" and low["turns"] == 2
    assert high["persona_id"] == "max" and high["total_usd"] == 3.0


def test_load_runs_reads_only_batch_files():
    with tempfile.TemporaryDirectory() as temp:
        folder = Path(temp)
        (folder / "a.json").write_text(json.dumps(fake_record([(10, 1)])), encoding="utf-8")
        (folder / "stray.json").write_text("not json", encoding="utf-8")
        (folder / "batch.jsonl").write_text(json.dumps({"persona_id": "pA", "interview_file": "a.json"}) + "\n\n", encoding="utf-8")
        runs = load_runs(folder / "batch.jsonl", folder)
    assert len(runs) == 1 and runs[0]["persona_id"] == "pA" and runs[0]["record"]["usage_total"]["input_tokens"] == 10


def test_seen_at_turn_ends_on_patient():
    record = fake_record([(1, 1), (1, 1), (1, 1)])
    assert [m["text"] for m in seen_at_turn(record["transcript"], 1)] == ["hola", "p1"]
    assert seen_at_turn(record["transcript"], 3)[-1]["text"] == "p3"
    try:
        seen_at_turn([{"role": "assistant", "text": "hola"}], 1)
        raised = False
    except ValueError:
        raised = True
    assert raised


def keep_last_two(items):
    return items[-2:]


def test_transcript_portions_adds_marker_only_when_trimmed():
    seen = [{"role": "assistant", "text": "hola"}, {"role": "patient", "text": "p1"}]
    trimmed, full = transcript_portions(seen, keep_last_two, "MARK")
    assert trimmed == full == "Assistant: hola\nPatient: p1"
    seen3 = seen + [{"role": "assistant", "text": "a1"}]
    trimmed, full = transcript_portions(seen3, keep_last_two, "MARK")
    assert trimmed == "MARK\nPatient: p1\nAssistant: a1"
    assert full == "Assistant: hola\nPatient: p1\nAssistant: a1"


def count_lines(text):
    """A fake token counter: one token per line, so totals are easy to check by hand."""
    return len(text.splitlines())


def test_trimming_replay_totals():
    # Two turns, keep last two items. Turn 1 sees 2 items: both kept, 2 vs 2.
    # Turn 2 sees 4 items: keeps 2 plus a marker line = 3, full = 4. Totals 5 vs 6.
    record = fake_record([(1, 1), (1, 1)])
    out = trimming_replay_of_run(record, count_lines, keep_last_two, "MARK")
    assert out == {"turns": 2, "trimmed_tokens": 5, "full_tokens": 6, "saved_pct": 100.0 * 1 / 6}


def test_trimming_replay_no_turns():
    out = trimming_replay_of_run(fake_record([]), count_lines, keep_last_two, "MARK")
    assert out["trimmed_tokens"] == 0 and out["full_tokens"] == 0 and out["saved_pct"] is None


def test_saved_and_gap_pct():
    assert saved_pct(75, 100) == 25.0
    assert saved_pct(0, 0) is None
    assert gap_pct(90, 100) == -10.0 and gap_pct(110, 100) == 10.0


def test_make_recorder_keeps_each_attempt():
    replies = iter([("bad", {"input_tokens": 100, "output_tokens": 10}), ("good", {"input_tokens": 100, "output_tokens": 20})])
    recorder = make_recorder(lambda prompt, user_input, model: next(replies))
    assert recorder("p", "u", "m")[0] == "bad"
    assert recorder("p", "u", "m")[0] == "good"
    assert [c["usage"]["output_tokens"] for c in recorder.calls] == [10, 20]
    assert recorder.calls[1]["reply"] == "good"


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
