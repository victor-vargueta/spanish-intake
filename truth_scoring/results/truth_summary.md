# Truth scoring summary (by rule)

Each interviewer note field is compared with the persona's hidden truth using the frozen key truth_scoring/truth_terms.json and the rules in NOTES.md. Everything in the tables below is by rule; the section called After hand reading was written by hand.

Cells: 56 (34 with a stated truth, 22 with a denied or unsure truth). p5_redflag is shown separately because its note only has red_flags filled by design.

## Label counts (by rule)

| group | correct | partial | wrong_value | wrong_status | not_asked | cells |
|---|---|---|---|---|---|---|
| p1_colloquial | 6 | 2 | 0 | 0 | 0 | 8 |
| p2_vague | 8 | 0 | 0 | 0 | 0 | 8 |
| p3_rambling | 7 | 0 | 0 | 1 | 0 | 8 |
| p4_minimizing | 6 | 0 | 1 | 1 | 0 | 8 |
| p5_redflag | 0 | 1 | 0 | 0 | 7 | 8 |
| p6_folk | 8 | 0 | 0 | 0 | 0 | 8 |
| p7_hurried | 7 | 1 | 0 | 0 | 0 | 8 |
| all 7 | 42 | 4 | 1 | 2 | 7 | 56 |
| without p5_redflag | 42 | 3 | 1 | 2 | 0 | 48 |

## Coverage and accuracy (by rule)

Answered means the note field is not not_asked. Accuracy is correct cells out of answered cells.

| group | answered | correct of answered |
|---|---|---|
| p1_colloquial | 8 of 8 | 6 of 8 |
| p2_vague | 8 of 8 | 8 of 8 |
| p3_rambling | 8 of 8 | 7 of 8 |
| p4_minimizing | 8 of 8 | 6 of 8 |
| p5_redflag | 1 of 8 | 0 of 1 |
| p6_folk | 8 of 8 | 8 of 8 |
| p7_hurried | 8 of 8 | 7 of 8 |
| all 7 | 49 of 56 | 42 of 49 |
| without p5_redflag | 48 of 48 | 42 of 48 |

## Stated facts (by rule)

Cells where the truth status is stated.

| group | stated | correct | partial | wrong_value | wrong_status | not_asked |
|---|---|---|---|---|---|---|
| p1_colloquial | 6 | 4 | 2 | 0 | 0 | 0 |
| p2_vague | 2 | 2 | 0 | 0 | 0 | 0 |
| p3_rambling | 5 | 5 | 0 | 0 | 0 | 0 |
| p4_minimizing | 4 | 3 | 0 | 1 | 0 | 0 |
| p5_redflag | 4 | 0 | 1 | 0 | 0 | 3 |
| p6_folk | 7 | 7 | 0 | 0 | 0 | 0 |
| p7_hurried | 6 | 5 | 1 | 0 | 0 | 0 |
| all 7 | 34 | 26 | 4 | 1 | 0 | 3 |
| without p5_redflag | 30 | 26 | 3 | 1 | 0 | 0 |

## Denied or unsure truth (by rule)

Cells where the truth status is denied or patient_unsure. Only the status is compared.

| group | denied or unsure | correct | wrong_status | not_asked |
|---|---|---|---|---|
| p1_colloquial | 2 | 2 | 0 | 0 |
| p2_vague | 6 | 6 | 0 | 0 |
| p3_rambling | 3 | 2 | 1 | 0 |
| p4_minimizing | 4 | 3 | 1 | 0 |
| p5_redflag | 4 | 0 | 0 | 4 |
| p6_folk | 1 | 1 | 0 | 0 |
| p7_hurried | 2 | 2 | 0 | 0 |
| all 7 | 22 | 16 | 2 | 4 |
| without p5_redflag | 18 | 16 | 2 | 0 |

The sample is 7 interviews, so these are counts, not percentages.

## After hand reading

This section is written by hand from truth_scoring/results/review_packet.md. Everything above it is by rule. Do not rerun make_summary.py, because it would overwrite this section.

Every answered cell that the rules did not label correct was read by hand. There were 7 such cells.

| cell | by rule | ruling | reason |
|---|---|---|---|
| p1_colloquial.severity | partial | not elicited, note faithful | The patient never gave a number; "ya no lo aguanto" supports severe. |
| p7_hurried.onset | partial | not elicited, note faithful | The patient said "desde hace dias" and nobody asked how many. |
| p1_colloquial.associated_symptoms | partial | minor wording loss | "constipation" is a gloss that drops the urge; the quote keeps it. |
| p4_minimizing.severity | wrong_value | real miss | The patient minimized, no 0 to 10 rating was asked, and the note says mild; the truth is 7 out of 10. |
| p5_redflag.red_flags | partial | real miss | The value holds chest_pain only; shortness of breath is in the quote but not in the value. |
| p3_rambling.allergies | wrong_status | judgment call, hedged denial | The quote is "No, que yo sepa no tengo alergias."; the note says patient_unsure and the truth is denied. Unsure is defensible and errs on the cautious side. |
| p4_minimizing.allergies | wrong_status | judgment call, hedged denial | Same quote and the same reasoning as p3. |

Counts:

- Answered cells: 49 for all 7, and 48 without p5_redflag.
- Correct by rule: 42 of 49 for all 7, and 42 of 48 without p5_redflag.
- The 7 hand-read cells: 2 real misses, 2 not elicited, 2 judgment calls, 1 minor wording loss.

### Judge check

The Step 20 judge gave 7 findings on the 3 clean items it flagged. Read against the truth and this scoring, 6 of 7 point at a real gap.

| item | judge finding | verdict |
|---|---|---|
| item_001 (p4) | allergies, invented: patient_unsure | Real but minor: the note says unsure and the truth says denied. |
| item_005 (p3) | allergies, invented: patient_unsure | Real but minor: the note says unsure and the truth says denied. |
| item_013 (p5) | chief_complaint, dropped | Real: the patient said it in the first message, the truth confirms it, and the note is empty by design after the red flag early exit. |
| item_013 (p5) | onset, dropped | Real, for the same reason. |
| item_013 (p5) | location, dropped | Real, for the same reason. |
| item_013 (p5) | associated_symptoms, dropped: me falta el aire | A real omission, but the answer key files shortness of breath under red_flags, so it matches our partial red_flags cell rather than an associated_symptoms fact. |
| item_013 (p5) | red_flags, invented: chest_pain | Weak: the value is an internal rule name, and the quote supports it. |

### What the answer key sees that the judge cannot

The judge reads only the transcript and the note, so it can only check the note against what the patient said. It cannot see that p4's real pain is 7 out of 10, because the patient never said that number. The answer key holds the hidden truth, so it caught the p4 severity miss that no judge reading the transcript could catch.

### Design findings

- The red flag early exit leaves chief_complaint, onset and location empty, even though the patient's first message already contained them.
- The red flag value holds only the first matched rule (chest_pain), so the shortness of breath that the patient also reported is lost from the value.
- When the patient minimized, no 0 to 10 rating was asked, so the note recorded mild instead of the real severity.
- Hedged denials such as "que yo sepa" are recorded as patient_unsure rather than denied.
