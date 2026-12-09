# Receipt extraction lab

Reproducible experiments behind the extraction design in [`SYSTEM_SKETCH.md`](../../SYSTEM_SKETCH.md) (sections 11–12e).
This is research code, not the app. The production pipeline will reuse the ideas (and probably `rows.py`,
`validate.py`, `prompt.py`), but not this CLI.

## Recommended pipeline (as tested)

```
PDF with text layer ──► pdftotext (+ MediaBox repair for Netto) ──┐
                                                                   ├─► rows "R001: …" ─► LLM (text, structured output,
Photo / image ──► Azure DocInt prebuilt-read (F0, free) ──────────┘    store hints) ─► receipt JSON with source_rows
                   └─► deskew per receipt, split side-by-side receipts,                │
                       cluster lines into rows (positions kept)                        ▼
                                                                         checks (validate.py) ──ok──► accept
                                                                                │ fail
                                                                                ▼
                                                           second opinion: LLM reads the image ──► review inbox
```

Why this shape (details and numbers in the sketch):

| Option | Result on our samples | Verdict |
|---|---|---|
| DocInt `prebuilt-receipt` | drops every discount line (schema has none), fails on Netto | ❌ |
| Content Understanding + gpt-6-luna | same quality as the LLM on images, worse on text, extra cost | optional only |
| LLM reads image directly | good, but misread 2 prices on a real photo whose errors cancelled out (Σ check passed!) | second opinion |
| **OCR rows + LLM text (hybrid)** | best on real + simulated photos, ~half the tokens, positions for highlighting | **main path** |

## Setup

- Python ≥ 3.10, `pip install -r requirements.txt` (Pillow, numpy), system package `poppler-utils` (`pdftotext`).
- Credentials come from the project `.env` (searched upwards): `AZURE_DOCINT_ENDPOINT/KEY`, `LLM_ENDPOINT`
  (Responses API URL), `LLM_API_KEY`, `LLM_MODEL`. Optional: `LLM_REASONING_EFFORT` (low|medium|high),
  `LLM_FALLBACK_MODEL` (stronger model for the second opinion).

## Usage (run from `research/extraction/`)

```bash
python -m lab extract ../../samples/receipts/* --out results/run1          # one receipt per file, auto routing
python -m lab extract p1.jpg p2.jpg --group                                 # several photos of ONE long receipt
python -m lab extract FILES --method vision --second-opinion                # force a path / enable fallback
python -m lab show results/run1/<name>.json                                 # lines, discounts, checks, notes
python -m lab simulate ../../samples/receipts/2026.*.png --out ../../samples/simulated
python -m lab golden results/run1 --out ../../samples/golden                # skeletons; verify by hand!
python -m lab score  results/run1 --golden ../../samples/golden
python -m lab.contentunderstanding create|analyze|delete …                  # reference only
```

All DocInt and LLM responses are cached in `.cache/` by content hash, so re-running costs nothing and does not
burn the F0 quota. Use `--no-cache` after changing nothing but wanting fresh model output.
`.cache/`, `results/` and everything under `samples/` are gitignored (they contain receipt data).

## Modules

| File | Purpose |
|---|---|
| `lab/docint.py` | DocInt client for F0: ≤4 MB recompression, rate limiter (~18 calls/min incl. polls), retry on 429 |
| `lab/pdf.py` | text layer via `pdftotext`; repairs malformed MediaBoxes (Netto eBons) by fitting the box to the text |
| `lab/rows.py` | row model; deskew by median line angle; splits side-by-side receipts; clusters lines into rows |
| `lab/prompt.py` | JSON schema + generic receipt rules (no store names) |
| `lab/knowledge.py` | store knowledge as data: `store_profiles/*.yaml` + verified golden files as few-shot examples (`--knowledge none\|profile\|examples\|both`) |
| `lab/debug.py` | static HTML debug page per result (`python -m lab debug`) |
| `lab/llm.py` | Responses API with strict structured output |
| `lab/validate.py` | Σ check, **per-VAT-rate check**, qty × price, **OCR cross-check** (amounts must appear in their source rows) |
| `lab/extract.py` | paths `text` / `hybrid` / `vision` / `auto`, second opinion |
| `lab/score.py` | comparison against hand-verified golden files |
| `lab/simulate.py` | synthetic "phone photos" from clean images (tilt, shear, fading, noise, blur) |

## Domain rules learned from the samples

- Paper receipts are black and white: never use colour (Lidl app shows discounts in blue, paper does not).
- `raw_text` = article name only, verbatim; never "fix" spelling (`Süssrahm` stays `Süssrahm`).
- Discounts: directly below an article → that article. Listed separately (dm after `Zwischensumme`) → attach only
  if the article is clearly named, else `receipt_adjustments`. Never force an assignment.
- The VAT block tells whether a coupon reduces the VAT base (dm partner coupon `2€ Dr. BEST` does not).
- Kaufland `Sie sparen 50% oder 0,74 EUR!` is savings *information*: the printed price is already reduced
  (`already_included=true`).
- Quantity / weight rows: Lidl inline, dm prefix, Netto and Globus **before** the article, Kaufland on the
  article row or **below** it. Globus uses decimal points and `#<EAN>` code rows.
- VAT letters are chain-specific (Lidl A=7 %, Netto/Kaufland A=19 %).
- PAYBACK / loyalty points are ignored entirely.
- Fiscal TSE data (till serial + transaction number) identifies a receipt uniquely → certain duplicate detection
  (same purchase photographed twice → same TSE; separate purchase a minute later → different TSE).

## Knowledge comparison (2026-12-08, 30 receipts incl. 12 real/web photos, improved checks)

| mode | all checks pass | input tokens |
|---|---|---|
| generic rules only (`--knowledge none`) | 29/30 | 70.1k |
| + store profiles (`profile`) | 30/30 | 72.7k |

The generic core does nearly all the work; short data profiles add the last bit for +4 % tokens. The only generic
failure is a receipt cut off in the photo. Learned examples (`examples`) need verified golden files first; their
effect is proven in the app (debug view shows which verified receipt was used).

## Known gaps

- Real photos so far: 3× dm + 3 Kaufland/Globus web photos. Still missing: faded/crumpled paper, flash glare,
  long receipts over several photos, Rewe/Aldi/Edeka, restaurant and fuel receipts.
- Images taller than 10,000 px would need tiling for DocInt (not needed so far).
- Side-by-side split is heuristic (needs a text-free vertical gutter and words + prices on both sides).
- Golden files are generated from results and must be verified by hand (`"verified": true`).
