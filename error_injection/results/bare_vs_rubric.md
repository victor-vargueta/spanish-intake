# bare_fields vs rubric

This compares the judge with the bare_fields prompt against the rubric prompt on the same 33 frozen items (26 with one planted error, 7 clean). Rubric run 1 is the Step 20 result; rubric run 2 is a rerun of the same prompt in Step 23a. The rules were frozen at tag step23a-rules2-frozen, before bare_fields was run.

A planted error counts as caught when the judge reports it on the planted field with the expected kind. A clean note counts as flagged when the judge reports anything on it. A failed item is one with no usable reply after 3 attempts; it counts as a miss or as not flagged (rule (i)).

## Planted errors caught on the right field and kind

| error type | out of | rubric run 1 | rubric run 2 | bare_fields |
|---|---|---|---|---|
| drop | 7 | 7 | 7 | 6 |
| flip_negation | 7 | 7 | 7 | 7 |
| invent | 7 | 7 | 7 | 7 |
| change_value | 5 | 5 | 5 | 5 |
| all | 26 | 26 | 26 | 25 |

## Clean notes

| measure | rubric run 1 | rubric run 2 | bare_fields |
|---|---|---|---|
| clean notes flagged, out of 7 | 3 | 3 | 3 |
| findings on the 7 clean notes | 7 | 7 | 9 |
| failed items, out of 33 | 0 | 0 | 0 |

## Run to run noise

Rubric run 1 and rubric run 2 have a different set of (field, kind) findings on 2 of 33 items. So rule (ii) counts a bare_fields vs rubric gap as real only if it is at least 2 items.

## Rule (ii), one sentence per metric

- Caught, all types: bare_fields 25 against rubric run 1 26 (gap 1, not real) and rubric run 2 26 (gap 1, not real) under rule (ii), which needs a gap of at least 2.
- Caught, drop: bare_fields 6 against rubric run 1 7 (gap 1, not real) and rubric run 2 7 (gap 1, not real) under rule (ii), which needs a gap of at least 2.
- Caught, flip_negation: bare_fields 7 against rubric run 1 7 (gap 0, not real) and rubric run 2 7 (gap 0, not real) under rule (ii), which needs a gap of at least 2.
- Caught, invent: bare_fields 7 against rubric run 1 7 (gap 0, not real) and rubric run 2 7 (gap 0, not real) under rule (ii), which needs a gap of at least 2.
- Caught, change_value: bare_fields 5 against rubric run 1 5 (gap 0, not real) and rubric run 2 5 (gap 0, not real) under rule (ii), which needs a gap of at least 2.
- Clean notes flagged: bare_fields 3 against rubric run 1 3 (gap 0, not real) and rubric run 2 3 (gap 0, not real) under rule (ii), which needs a gap of at least 2.
- Findings on clean notes: bare_fields 9 against rubric run 1 7 (gap 2, real) and rubric run 2 7 (gap 2, real) under rule (ii), which needs a gap of at least 2. Rule (ii) is stated in items, but this metric counts findings, so here the threshold of 2 is applied to the findings count.

Failed items: bare_fields 0, rubric run 1 0, rubric run 2 0.

## The original bare run

The first bare prompt named no fields. Only 19 of 33 items have a usable reply; 14 failed after 3 attempts, because the judge used field names outside the eight and the parser rejects the whole reply. Bare is not scored and has no catch rate. Its usable results stay in results/bare/.
