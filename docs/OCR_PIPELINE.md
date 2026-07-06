# CashPilot — OCR Pipeline

**Phase:** 12 of 20
**Status:** Draft for approval
**Depends on:** [TDD.md](./TDD.md) §3, [ARCHITECTURE.md](./ARCHITECTURE.md) Flow B
**Last updated:** 2026-07-06

---

## 1. Azure Document Intelligence — Request/Response Contract

Uses the **prebuilt-receipt** model (`prebuilt-receipt`), which already extracts
close to the PRD's exact field list natively — this is why TDD §3 chose it over a
generic OCR + custom-LLM-structuring two-step:

```
POST /documentModels/prebuilt-receipt:analyze
  body: the receipt image or PDF (binary or URL)
→ 202 Accepted, Operation-Location header
GET {Operation-Location}  (poll until status=succeeded)
→ fields: MerchantName, TransactionDate, TransactionTime, Total, Subtotal,
  TotalTax, TotalPrice per Item{Description, Quantity, Price},
  each field with its own `confidence` score
```

**PDFs need no separate conversion step.** An earlier assumption (PRD §6, TDD)
implied a PDF→image/text pre-processing stage before OCR — Document Intelligence
accepts PDF input to the same `prebuilt-receipt`/`prebuilt-invoice` endpoint directly.
This simplifies the v1.1 PDF pipeline to "same call, different input mimetype," not a
separate conversion library.

---

## 2. Confidence Blending

The single blended confidence TDD §6 references is a weighted combination of the
critical fields' native confidence — `Total` weighted highest (a wrong total is the
worst possible error), then `MerchantName` and `TransactionDate`. A **missing**
critical field (no `Total` detected at all) is treated as confidence `0` for that
field, not omitted from the average — a receipt Document Intelligence couldn't find a
total on should never average out to "confident" just because the merchant name was
clear.

---

## 3. Vision-LLM Fallback

Triggered when: blended confidence < threshold (starting at 0.6, separate from the
0.75 confirmation threshold in TDD §6 — this one decides whether to even trust the
primary provider's structuring before confidence-gating the user-facing confirmation),
**or** the primary call fails/times out outright. Provider failure and low confidence
converge to the same fallback branch — an outage is handled identically to a bad
scan, not as a special case requiring separate error-handling logic.

Fallback: send the raw image to a vision-capable LLM (Claude/GPT-4o) with a
structured-extraction prompt requesting the identical schema Document Intelligence
returns, so downstream code never needs a provider-specific shape.

---

## 4. `ReceiptStructuringService` — One Normalized Schema

Regardless of which provider (or fallback) produced the data, everything converges
into one `StructuredReceipt` domain entity before merchant normalization or category
classification ever sees it. Neither of those downstream steps checks which OCR
provider ran — this is the concrete payoff of `domain/interfaces/ocr_provider.py`
(FOLDER_STRUCTURE.md).

**Currency detection is a real edge case, not an afterthought:** a receipt often has
no explicit currency code, just a number. Resolution order: (1) an explicit
symbol/code in the raw OCR text (`$`, `S$`, `¥`, `Rp`, ISO codes), (2) fall back to
the user's base currency. This is a deliberate heuristic, not guaranteed-correct —
worth surfacing to the user as a lower-confidence signal (feeding §2's blend) rather
than silently assuming base currency for a receipt that might actually be in a
foreign currency with an OCR-illegible symbol.

---

## 5. Cost Shape

Document Intelligence's prebuilt-receipt model is priced per page, in the
low-cents range — cheap enough to run on every receipt unconditionally. The
vision-LLM fallback costs meaningfully more per call, which is exactly why it's a
fallback triggered on a minority of receipts (§3), not the primary path — the same
cheap-primary/expensive-fallback shape as the AI provider tiers in TDD §2.

---

## Next Phase

**Phase 13 — AI Engine.** Will detail the `AIProvider` interface's concrete methods,
provider-routing configuration, cross-provider fallback (not just cross-tier), and
cost governance per user.

Waiting for your approval before proceeding.
