# Truth scoring summary (by rule)

Each interviewer note field is compared with the persona's hidden truth using the frozen key truth_scoring/truth_terms.json and the rules in NOTES.md. Everything below is by rule: no cell has been read by hand yet.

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

pending
