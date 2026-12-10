# Product matching

Every receipt line is mapped to a **generic product** (`'JA! H-MILCH 1,5% 1L'` → `H-Milch 1,5%`) in a **leaf
category** of the catalog. Matching runs after extraction and checks, once per receipt.

## Overview

```mermaid
flowchart TD
    L[Receipt line] --> A{Learned alias?<br/>store chain, then global}
    A -- yes --> DONE[Product assigned]
    A -- no --> B[Batch of all unmatched lines]
    B --> E[LLM explores the catalog<br/>with tools]
    E --> R[Strict JSON answer<br/>per line]
    R --> P{Existing product?}
    P -- yes --> DONE
    P -- no --> N[New product<br/>optional new leaf category]
    N --> DONE
    DONE --> S[Alias saved<br/>next time without LLM]
    DONE --> C{Confidence ≥ threshold?}
    C -- no --> REV[Receipt goes to review]
```

1. **Aliases.** The normalized line text is looked up among learned aliases, first for the store chain, then
   globally. A hit assigns the product directly, without an LLM call. User corrections are saved as aliases with
   confidence 1.0.
2. **Exploration.** All remaining lines of the receipt go to the LLM in one batch. The prompt contains only the
   top-level categories and a few fuzzy-search candidates per line, never the whole catalog. The model explores
   the rest with tools.
3. **Answer.** The model answers with strict JSON (`product_id` or a new product name, leaf category, confidence,
   pack size). Every answer becomes an alias, so the same text never needs the LLM again.

## Exploring the catalog

The catalog is shown step by step, so each step only returns what the model asked for. This keeps the prompt
small however large the catalog grows, and keeps each tool result short enough for small models.

| Tool | Returns |
|---|---|
| `outline(category_id)` | The subcategories of a group, up to three levels deep, with synonyms, product counts and a `[leaf]` mark. `''` = top level. |
| `products(category_id)` | The products filed in **one leaf** (`#id name`). A group returns an error that points back to `outline`. |
| `search(query)` | Fuzzy search (PostgreSQL `pg_trgm`) over product names, learned receipt texts and category names and synonyms. |

```mermaid
sequenceDiagram
    autonumber
    participant M as Matching
    participant L as LLM
    participant C as Catalog (PostgreSQL)

    M->>C: top-level categories + fuzzy candidates per line
    M->>L: lines, top level, candidates
    L->>M: outline("food.dairy"), outline("drinks")
    M->>C: subcategories with counts
    M-->>L: food.dairy.milk [leaf] 3 products, food.dairy.cheese [leaf] 7 products, …
    L->>M: products("food.dairy.milk"), products("drinks.water")
    M->>C: products of the two leaves
    M-->>L: #68 H-Milch 1,5%, #145 Vollmilch, … / #142 Mineralwasser
    L->>M: search("Emmentaler")
    M-->>L: #284 Emmentaler 45% - Molkereiprodukte & Eier › Schnitt- & Hartkäse
    L->>M: final JSON (no more tool calls)
    M->>C: assign products, save aliases
```

- The model calls several tools per round, typically one `outline` per fitting group, one `products` per fitting
  leaf and one `search` per unclear line.
- It may take up to 8 rounds. The last round offers no tools, so the model has to answer.
- Store labels and brands are left out of search queries (`'KLC Miwa medium'` → `search("Mineralwasser")`).

### Example

A receipt with the lines `KLC Miwa 6/1,5`, `KLC.Emment.Stück`, `Eier Bodenhaltung`, `Oetk.V.Knusp.Honey`:

| Round | Tool calls |
|---|---|
| 1 | `outline(drinks)` · `outline(food.dairy)` · `outline(breakfast)` |
| 2 | `products(drinks.water)` · `products(food.dairy.cheese)` · `products(food.dairy.eggs)` · `products(food.pantry.cereals)` |
| 3 | `search("Emmentaler")` · `search("Knuspermüsli Honig")` |
| 4 | answer: `#142 Mineralwasser` · `#284 Emmentaler 45%` · `#187 Bodenhaltungseier` · `#172 Granola` |

## Decisions the model makes

- **Reuse or create.** It reuses an existing product when it is the same generic thing (brands, scents and
  marketing variants don't count). It keeps apart what changes the price comparison, such as fat level, organic
  or sugar-free. Otherwise it creates a new product.
- **New categories.** For a real gap it may propose a new leaf under an inner category. The leaf stays
  unconfirmed (badge "Neu") and the receipt goes to review.
- **Confidence.** Cryptic abbreviations and lines that only name a counter or department (`Metzgerei Bedienung`)
  get a low confidence, so the user decides.

## Traceability

Every matching run stores its decisions in the receipt's extraction trace:
- the tool calls (`explored`);
- rounds and token usage, including cached tokens;
- reused and newly created products;
- proposed categories.

The debug view of a receipt shows them as "Katalog erkundet".

## Catalog assistant

The catalog assistant uses the same three tools, plus `product_details` and the proposal tools. The chat shows
what it looked at before answering, for example `Gliederung: Molkereiprodukte & Eier` ·
`Produkte: Joghurt & Quark` · `Suche „Skyr“`.
