# Store profiles (data, not code)

One YAML file per chain. Used by the extraction pipeline (backend `app/extraction/knowledge.py`) and the lab.

- `display_name`: the market name the app shows and groups by (e.g. `Netto` for every Netto branch).
- `names`: how the chain's name is printed (case-sensitive; 'Netto' also appears in every VAT table as a word,
  so prefer specific forms like `NETTO-ONLINE`, `Marken-Discount`).
- `identifiers`: strongest signal — VAT ID, tax number, till-serial prefix printed on the receipt.
- `layout_notes`: optional hints for the LLM. **Keep them short**; the generic rules already cover most layouts and
  verified receipts of the chain are added automatically as learned examples. Bump `version` when you change them
  (the debug view shows which version was used).

A chain without a profile still works (generic rules); the profile only improves store recognition and hints.
