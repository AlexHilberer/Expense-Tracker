# The evaluation journey

What the evaluation (see [evaluation.md](evaluation.md)) showed about the model steps of the Expense Tracker, and what
changed because of it, on 30 December 2026. Each step is a run in the MLflow experiment `expense-tracker-evaluation`
(run id in brackets). Numbers are means over three runs, dev / test, and a difference of up to 0.05 is called no
difference (the run-to-run spread is taken as 5 percentage points).

Read the numbers with these limits in mind:

- **The reference is the user's own confirmed receipts:** 18 receipts with a stored reading (10 dev, 8 test), 98 product
  lines. Both parts are small, so the intervals are wide and there is no sealed holdout.
- **Fields the person never corrected come from the model itself.** The extraction reference is therefore the final
  state, and where nobody changed a value it is an earlier answer of the same model.
- **The prompts were shaped on these receipts,** so the extraction numbers are optimistic.
- **Categories reflect the person's choices.** Several matching errors are taste (a gift basket filed under food, a
  hand vacuum under electronics), not mistakes.

## Baseline (`64446f84`)

| Step | Measure | Dev | Test |
|---|---|---|---|
| Extraction | receipts read exactly (header, every line, VAT block, payments), first run | 0.80 | 0.88 |
| Extraction | confirmed lines read right (amount, quantity, type, discounts, VAT code) | 0.96 | 0.98 |
| Extraction | receipts that pass the checks | 0.90 | 1.00 |
| Extraction | tokens / seconds for all receipts of the part | 48.7k / 112 | 44.1k / 95 |
| Matching | category at the leaf | 0.86 | 0.91 |
| Matching | category one level up | 0.92 | 0.94 |
| Matching | lines a person filed by hand, leaf | 0.70 | 0.78 |
| Matching | share of items answered differently between runs | 0.07 | 0.08 |
| Matching | tokens | 152k | 150k |

The extraction is at its ceiling on this reference: amounts, quantities, types, discounts and VAT codes are right on
almost every line; the exact-receipt share varies between runs only because of the spelling of article names. The
confidence of the matching is well calibrated (expected calibration error about 0.05), and of the lines it files with
confidence 0.85 or more, 0.92 (dev) and 0.95 (test) are in the right leaf.

## Steps

### 1. Measure the reference before tuning (`8605f639`, `265daafc`)
Two first baselines were thrown away because the scoring was incomplete or too strict: the first ignored VAT codes, the
VAT block and payments, the second compared the VAT block entry by entry, although a block line without a rate (the
total line) and codes the model wrote differently are not errors. Scoring now checks that every confirmed VAT amount
appears in the reading. This changed the measure, not the system.

### 2. The VAT check no longer rejects a code without a printed rate (`c711ca90`)
One confirmed receipt failed the plausibility check of the extraction: its VAT block lists a code without a rate, the
check dropped that entry and added the article of that code to the other rate. The check now keeps such an entry when
an article carries its code; a total line such as "Summe" is still ignored. Receipts that pass the checks: 0.90 to 1.00
on dev, 1.00 on test. This is a deterministic fix (the confirmed state of that receipt now passes as well), so no
reading changed; it avoids a needless review and a paid second reading from the image.

### 3. Lower reasoning effort (`4a02ad65`) - adopted for cost and time, quality unchanged
With `LLM_REASONING_EFFORT=low` the leaf accuracy is 0.84 / 0.90 (baseline 0.86 / 0.91) and the category one level up
0.89 / 0.92 (0.92 / 0.94): no difference. Lines a person filed by hand: 0.58 / 0.77 (0.70 / 0.78); the dev value
is 0.12 lower and sits on 11 lines, so it is a hint to look at again with more receipts, not a finding. Tokens fall by
about 16 % in the matching and 8 % in the extraction, the time of the extraction by about a quarter.
Quality counts as unchanged, so the setting was adopted for the saving: `LLM_REASONING_EFFORT=low` in the `.env` of the
running app on 30 December 2026. To go back, remove the line and recreate the container.

### 4. A stronger model as a ceiling (`532a8e1e`) - no difference, never adopted
The strongest model of the gateway, used only to see how far a better model would get on the same lines: leaf 0.83 / 0.93,
one level up 0.93 / 0.98, flip rate 0.04: no difference to the baseline in any of these (the largest step is +0.03 on
test). The reference, not the model, is the limit: the remaining errors are taste or cryptic texts (names cut off at the
print width, a counter without a product name). It is not used in the pipeline.

## Tried and not changed
- Matching prompt: the seven dev errors (names cut off or abbreviated, a gift basket, a bag without a product name, a
  butcher counter) show no pattern a prompt could fix; the learned aliases already carry the person's conventions to the next
  receipt.
- Second reading from the image: not measured, it runs only when the checks fail and is used on one receipt.

## Open
- More confirmed receipts (40 or more, other chains) would narrow the intervals; each receipt the person confirms
  becomes part of the reference automatically.
- Document Intelligence (OCR) is outside this evaluation.
