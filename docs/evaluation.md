# Evaluation

How well does the model read a receipt, and how well does it file the lines? The evaluation asks the model again
for receipts you have confirmed and compares the answer with the state you left. It never changes data, runs only by
hand, and logs numbers (no receipt content) to MLflow. The history of changes and their effect is in
[evaluation-journey.md](evaluation-journey.md).

## What is the reference

The reference is the database itself: a receipt with `verified = true` was confirmed or corrected by a person, so its
final lines, amounts and products are the truth. Nothing is labelled by a model.

- **Extraction:** the rows the model saw (`extraction_runs.rows`, from OCR or the PDF text layer) are sent through
  the same prompt again. Document Intelligence is not called and not tested. The answer is compared with the
  confirmed receipt: total, date, receipt adjustments, and every confirmed line (amount, quantity, unit price,
  type, discounts, name).
- **Matching:** the lines of confirmed receipts are matched again, as the model would see them on the day the
  receipt arrived. Scored at three levels: the leaf category, the category one level up and the top-level group
  (the taxonomy grows with use, so the leaf alone is harsh), and the product (same id when it was already known,
  otherwise a name that is nearly the same).
- `strong` lines are those a person chose (`match_source = 'user'` or a user alias). The others were accepted as
  proposed, which counts as agreement only if the person looked at them.

## Avoiding leakage

- The learned example in the extraction prompt never comes from the same upload (`examples_provider` excludes it).
- For matching, the aliases of the receipt's own texts are removed, and so are products and learned categories that
  exist only because of this receipt. The model therefore has to find or create them again, as it did the first time.
  Because most products occur on one receipt only, most lines are new products; the category is the fair measure.
- All of this happens inside a savepoint that is rolled back. The command still refuses to run against the live
  database host (`central-postgres`) unless `--live` is given, because the savepoint holds row locks while the
  model thinks.

## Dev and test parts

Receipts are split by a hash of their id: about 70 % dev, 30 % test. Tune on the dev part, look at dev errors
only, and use the test part to accept a change. With about twenty receipts both parts are small and there is no
sealed holdout, so the run-to-run spread is taken as **5 percentage points**: a difference inside ±0.05 is neither
better nor worse (`metrics.verdict`, logged as `vs_baseline.<task>.verdict`). A change inside the band can still be
kept for another reason (fewer tokens, a deterministic fix), but its quality is called unchanged. The Wilson
intervals are shown next to the numbers.

## Running it

Restore a copy of the data into a throwaway Postgres and run the evaluation there:

```bash
docker compose -f docker-compose.dev-db.yml up -d
# dump the schema of the live database and load it into the copy (the receipts are private: keep the dump out of the repo)
pg_dump --no-owner --no-privileges -n <schema> <live url> | grep -v '^CREATE EXTENSION\|^COMMENT ON EXTENSION' \
  | docker exec -i expense-tracker-dev-db psql -U expenses -d expenses -q
docker compose -f docker-compose.eval.yml --profile eval run --rm eval evaluate --runs 3 [--extraction|--matching] [--tag-baseline]
```

`MLFLOW_TRACKING_URI` in `.env` switches the logging on (experiment `expense-tracker-evaluation`; the run tagged
`baseline` is compared paired, per line, with a confidence interval and McNemar's p). Without it the numbers are only
printed. `--runs 3` repeats the model calls and reports the spread and the flip rate (share of items answered
differently between runs). The evaluation needs `mlflow-skinny` (`backend/requirements-eval.txt`), which the eval
container installs on start.

## Settings that were measured

`LLM_REASONING_EFFORT` is `low` in production since 30 December 2026: no difference in quality on the reference, about
16 % fewer tokens in the matching and a quarter less time in the extraction (see the journey). Measure a change of
model or effort with `docker compose -f docker-compose.eval.yml --profile eval run --rm -e LLM_REASONING_EFFORT=<level> eval evaluate --runs 3`.

## Limits

- About twenty receipts, mostly a few chains: the intervals are wide and the receipts of one chain resemble each other.
- The prompts were shaped on these receipts, so the extraction numbers are optimistic.
- Categories depend on the person who filed the products. A line the person never looked at counts as correct.
- Document Intelligence (the OCR) is outside the evaluation.
- A value the person never changed is the model's earlier answer, so unchanged fields are a weak reference.
