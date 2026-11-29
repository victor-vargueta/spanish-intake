# Step 23: cost per interview and trimming replay

## What this is

This page shows what each of the 7 simulated interviews cost to run, and how many tokens the transcript trimming rule saved.

**Interviewer cost.** It comes from the token counts the interviewer saved in each run file (`usage_total`). Those counts include every retried attempt; no run had a retry.

**Judge cost.** It comes from one real call of the judge (prompt "rubric") on each run's final note, made in this step and saved to `judge_real_notes.json`.

**Not counted.** The patient simulator is the test harness, not the product, so its tokens are left out.

**Prices.** USD per 1 million tokens, from `pricing.json` (confirmed 2026-11-29, source: OpenAI pricing page):
- Interviewer gpt-5.4-mini-2026-03-17: input 0.75, output 4.5.
- Judge gpt-5.4-2026-03-05: input 2.5, output 15.0.

Cached input discounts are ignored, so every dollar figure is an upper bound.

## Cost per interview

| persona_id | turns | retries | interviewer_in | interviewer_out | interviewer_usd | judge_in | judge_out | judge_usd | total_usd |
|---|---|---|---|---|---|---|---|---|---|
| p1_colloquial | 7 | 0 | 5459 | 589 | 0.006745 | 1199 | 12 | 0.003178 | 0.009922 |
| p2_vague | 10 | 0 | 7675 | 616 | 0.008528 | 1205 | 12 | 0.003193 | 0.011721 |
| p3_rambling | 5 | 0 | 3978 | 435 | 0.004941 | 1142 | 35 | 0.003380 | 0.008321 |
| p5_redflag | 0 | 0 | 0 | 0 | 0.000000 | 940 | 91 | 0.003715 | 0.003715 |
| p6_folk | 6 | 0 | 4785 | 546 | 0.006046 | 1195 | 13 | 0.003182 | 0.009228 |
| p7_hurried | 7 | 0 | 5465 | 565 | 0.006641 | 1188 | 12 | 0.003150 | 0.009791 |
| p4_minimizing | 8 | 0 | 6184 | 528 | 0.007014 | 1136 | 54 | 0.003650 | 0.010664 |
| mean | 6.1 | 0.0 | 4792.3 | 468.4 | 0.005702 | 1143.6 | 32.7 | 0.003350 | 0.009052 |
| min | 0 | 0 | 0 | 0 | 0.000000 | 940 | 12 | 0.003150 | 0.003715 |
| max | 10 | 0 | 7675 | 616 | 0.008528 | 1205 | 91 | 0.003715 | 0.011721 |

## Trimming replay

On each turn the interviewer saw the first patient message plus the last 6 transcript items, with a short "earlier messages omitted" line when anything was dropped.

For every turn of every run, this replay counts the tokens of that conversation part, then the tokens of the full conversation up to the same turn, and totals both per run. Counts are tiktoken o200k_base estimates. No model was called.

| persona_id | turns | trimmed_tokens | full_tokens | saved_pct |
|---|---|---|---|---|
| p1_colloquial | 7 | 810 | 1104 | 26.6 |
| p2_vague | 10 | 1053 | 1767 | 40.4 |
| p3_rambling | 5 | 643 | 727 | 11.6 |
| p5_redflag | 0 | 0 | 0 | n/a |
| p6_folk | 6 | 747 | 950 | 21.4 |
| p7_hurried | 7 | 778 | 1010 | 23.0 |
| p4_minimizing | 8 | 873 | 1262 | 30.8 |

All runs pooled: trimmed 4904, full 6820, saved 28.1%. p5_redflag had no interviewer turn, so its saved_pct is n/a.

**Exact prompts cannot be rebuilt.** The note state on each turn was not saved; only the final note was. So the full prompt (answered fields and next_fields hints) cannot be rebuilt for turn 2 onward, and the replay compares the conversation part only. That part is the only piece trimming changes, but the percent saved on the whole prompt is smaller than the percent above.

**Sanity check of the estimate.** On turn 1 the note is empty, so that prompt can be rebuilt exactly (system prompt plus turn message). The gap is the tiktoken estimate against the logged real input tokens, as a percent of the logged count:
- p1_colloquial: estimate 708, logged 718, gap -1.4%.
- p2_vague: estimate 710, logged 720, gap -1.4%.
- p3_rambling: estimate 723, logged 733, gap -1.4%.
- p5_redflag: no interviewer call, nothing to check.
- p6_folk: estimate 714, logged 724, gap -1.4%.
- p7_hurried: estimate 709, logged 719, gap -1.4%.
- p4_minimizing: estimate 716, logged 726, gap -1.4%.

A gap that stays the same size on every run points to the fixed wrapping the API adds around each message, not to a tokenizer mismatch.

## Limits

- The patients are simulated, so the conversation lengths may not match real patients.
- Prices ignore cached input discounts, so every cost is an upper bound.
- tiktoken o200k_base is an estimate of the tokenizer, not the billed count.
- The patient simulator is excluded; it is the test harness, not the product.
- p5_redflag ends early on a red flag before any interviewer call, so it is cheap by design and pulls the mean and min down.
- The judge figure is one judge call per note on these 7 notes; another call could return a different reply length.
- The trimming replay covers the conversation part only, because the per turn note state was not saved.
