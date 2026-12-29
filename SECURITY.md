# PAGEBOND security notes

## Money safety

- Exact integer wei everywhere; bond B 0.1–5 GEN, challenge
  **C == B exactly** (capped at B, overpay rejected), appeal
  **A == B + C** for either appellant (symmetric to the pot).
- Only `CLAIM_FALSE` ever
  slashes/transfers. `FETCH_ERROR` is inconclusive everywhere:
  verify retries bounded at 3 attempts then refund-cancel;
  challenge fetch errors void the round; appeal fetch errors
  refund only the appeal stake and settle V1 (see below), stakes
  refunded via credits and a 24h cooldown.
- Conservation asserted on every money write:
  `deposited == held + pool + credits_outstanding + withdrawn`.
- Pull payments only. `withdraw()` zeroes the credit and updates
  totals **before** `emit_transfer`; a re-entrant withdraw sees an
  empty credit (covered by test with a transfer hook).
- Terminal positions must hold 0 wei, enforced in `_save`.
- No operator, no admin key, no pause, no upgrade path. The pool
  is a permanent protocol reserve with **no beneficiary and no
  withdrawal function** (burned-to-pool trustless sink, see
  README rationale); `get_pool_stats()` reports it. Pool funds
  can never be recovered, including by the deployer — by design.

## Verdict safety

- No LLM. ALLOW requires the normalized quote (≥24 chars, ≥4
  words) verbatim in the **visible text**: comments,
  script/style/head/title/noscript/template, metadata and
  hidden/`display:none` elements stripped before matching.
  Normalization exact: entities decoded, zero-width removed, NFC,
  whitespace collapsed, case preserved.
- Fetch policy: https only; credentials, IP literals (incl.
  bracketed/all-numeric), localhost, `.local`/`.internal`,
  dotless and raw-IDN hosts rejected (punycode accepted); body
  cap 256 KiB; strict UTF-8; only 200 can ALLOW/CLAIM_FALSE;
  Fixed reason-code
  table in the contract header and README.
- Validators independently fetch and must agree on outcome and
  category (OK / CLAIM_FALSE / FETCH_ERROR);
  disagreement settles nothing and moves no money. Leader
  evidence is consistency-checked (requested_url must equal the
  position URL).
- Every judgement records evidence: timestamp, status
  category/code, requested requested URL, body SHA-256, quote SHA-256,
  reason_code (last 20 in `evidence_history`).
- Canonical URL: lowercase host, strip `:443`/fragment/trailing
  slash, percent-decode unreserved, resolve dot segments, query
  pairs kept+sorted — respellings cannot duplicate a position.
- Self-challenge rejected; challenge strictly before expiry;
  24h cooldown after each settled/voided round; max 10 settled
  rounds; only the provisional loser may appeal, once per round,
  within 300s; settle only after the window; settle takes
  precedence over expire for a PENDING round crossing expiry.
- Block datetime required; no local-clock fallback.

## Known risks / deductions (adversarial self-review)

1. **Redirects invisible (probe-proven).** Probe run 28/12/2026 (Studionet, Gau wallet, probe
0x255Fd7AbA920E2bFdCae99b523C2D595158f21fF, docs/probe-results.json):
response exposes only body/headers/status; status is real (200/404);
redirects are followed invisibly (httpbin redirect to example.com
returned 200 + target body, no final_url/url attribute); oversized
300000-byte body returned whole; invalid host raises. Therefore a
claim binds to the content served for the URL after redirects and
the submitter bears redirect risk; there is no policy-violation
category. Evidence records the requested URL.
   A URL that redirects to a page still containing the quote
   ALLOWs; if the redirect target drops the quote, CLAIM_FALSE.
2. **Downtime timing, bounded.** A challenger can still time a
   challenge during downtime, but FETCH_ERROR now voids the round
   and refunds C — the owner cannot lose B to infrastructure, and
   the 24h cooldown prices repeated void-round griefing (the
   challenger still pays gas and locks C until the credit is
   withdrawn). Symmetrically, an owner whose page truly went
   false can be saved by a fetch error on appeal; V1 settles
   rather than settling false. Inconclusive means inconclusive.
3. **404/410 treated as FETCH_ERROR**, not CLAIM_FALSE: a deleted
   page voids rounds instead of slashing. Deliberate (a CDN 404
   is indistinguishable from deletion at this surface), but it
   weakens "link rot is punished" for hard deletions.
4. **Page flip-flop / cloaking.** The owner controls many pages;
   a page can serve the quote to validator fetchers and something
   else to humans, or flip between challenge and appeal fetches.
   Body hash + evidence are recorded per judgement, but dynamic
   pages legitimately differ, so hash equality is not required
   for consensus. Inherent to fetch-based claims.
5. **Visible-text extraction is regex-based.** Nested same-tag
   hidden blocks, malformed HTML, CSS-class-based hiding (no
   stylesheet evaluation), `aria-hidden`, off-screen positioning
   and image-rendered text are not reliably classified. A quote
   hidden by CSS class still counts; a quote split by inline
   markup with no spaces may miss. Presence in extracted text
   proves presence, not prominence or truth.
6. **Leader evidence trust.** Validators agree on outcome +
   category, not on body hash/final URL; within a category the
   leader's recorded evidence could be inaccurate (bounded by the
   consistency checks). Money only follows the agreed category.
7. **Timing games.** Challenge at expiry−1s is allowed and the
   round resolves past expiry; the owner cannot recover B until
   it settles. Appeal window 300s may be short for a human on a
   slow network; missing it settles the provisional verdict.
8. **Sybil challenge.** Nothing stops the owner challenging via
   their own second wallet — economics net to zero minus fees,
   and C == B plus cooldown cap the farming rate; the demo must
   use a genuinely separate challenger to be meaningful.
9. **Cooldown vs short lifetimes.** A position with lifetime
   under 24h effectively allows one round; after a settled ALLOW
   near expiry the claim is unchallengeable until it expires.
   Anti-griefing bought with reduced challengeability.
10. **Storage growth.** Position list, per-position JSON and
    20-entry evidence history grow unboundedly; `get_positions`
    pages at 50. Fine for testnet demo scale, not mainnet.
11. **Chain/config uncertainty.** Web app targets Bradbury /
    chain 4221 context with a placeholder contract address; the
    exact genlayer-js chain export must be verified at deploy.
