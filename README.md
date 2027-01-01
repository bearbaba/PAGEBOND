# PAGEBOND

Bonded standing claims about live web pages, on GenLayer testnet.
An owner bonds 0.1–5 GEN (bond **B**) that an https page contains a
verbatim quote in its **visible text**. Anyone with a second wallet
may challenge by bonding **C == B exactly**. The contract fetches
the page inside validator consensus and judges deterministically —
**there is no LLM verdict**.

## Three outcomes — only one slashes

| Outcome | Meaning | Money |
|---|---|---|
| `ALLOW` | normalized quote found verbatim in visible text | claim stands |
| `CLAIM_FALSE` | page read, quote absent (`QUOTE_ABSENT`) | **only outcome that slashes/transfers** |
| `FETCH_ERROR` | inconclusive: network, non-200, redirect to same/unknown target, empty/oversized body, invalid UTF-8 | **never slashes** — retries/refunds below |

Quote rules: at least 24 normalized chars and 4 words. Normalization
is exact and identical for quote and visible body: HTML entities
decoded, zero-width chars removed, unicode NFC, whitespace runs
collapsed, case preserved. Visible text strips comments,
script/style/head/title/noscript/template blocks, metadata and
hidden/`display:none` elements before matching, so a quote stuffed
into a comment or script never produces ALLOW.

## Bond symmetry, cooldown, rounds

- Challenge bond **C == B** exactly (cap and floor are both B;
  overpay is rejected, neither side can out-stake the other).
- Appeal bond **A == B + C == 2B for either appellant** — symmetric
  to the contested pot, whoever lost the provisional verdict.
- One challenge round per position per **24h cooldown** after any
  settled or voided round.
- At most **10 settled rounds** per position lifetime; void
  FETCH_ERROR challenge rounds don't consume the cap but still
  cool down. `total_challenges` counts every valid challenge
  (settled + void); an appeal FETCH_ERROR settles V1 and counts
  as settled, never void.
- One appeal per round, by the provisional loser, within 300s.
- One active position per (owner, canonical URL). Canonicalization:
  lowercase scheme/host, strip `:443` (leading zeros normalized),
  strip fragment, percent-decode unreserved chars (uppercase other
  escapes), resolve dot segments, strip trailing slash, keep query
  pairs (duplicates preserved) sorted by (key, value). Raw IDN
  hosts are rejected — submit punycode (`xn--…`).

## Expiry boundary

A challenge must **start strictly before** `expires_at`. A PENDING
round that crosses expiry resolves by round rules: settle/appeal
take precedence and `expire()` only works with no open round. A
final ALLOW landing after expiry returns to LIVE only so `expire()`
can immediately refund B; no new challenge can start at/after
expiry. Verify requires `now < expires_at`; expire requires
`now >= expires_at`.

## Payout table (every branch; C = B, A = B + C = 2B)

| Branch | Owner | Challenger/Appellant | Pool | Position |
|---|---|---|---|---|
| cancel (OPEN) | +B credit | — | — | CANCELLED |
| verify ALLOW | B stays locked | — | — | LIVE |
| verify `QUOTE_ABSENT` | −B | — | +B | FORFEITED |
| verify FETCH_ERROR, attempts 1–2 (grace) | no move | — | — | stays OPEN, retry or cancel |
| verify FETCH_ERROR, 3rd attempt | +B credit (refund, once) | — | — | ABORTED |
| challenge FETCH_ERROR (void round) | B stays locked | +C credit (refund) | — | LIVE + 24h cooldown |
| challenge ALLOW/CLAIM_FALSE (provisional) | no move yet | C locked | — | PENDING, 300s appeal window |
| settle ALLOW (no appeal) | +C credit, B locked | −C | — | LIVE + cooldown |
| settle CLAIM_FALSE (no appeal) | −B | +(B+C) credit | — | CLOSED_FALSE |
| appeal → ALLOW | +(C+A) credit, B locked | −C (−A if challenger appealed) | — | LIVE + cooldown |
| appeal → CLAIM_FALSE | −B (−A if owner appealed) | +(B+C+A) credit | — | CLOSED_FALSE |
| appeal → FETCH_ERROR, V1 CLAIM_FALSE | +A credit (appeal stake only) | +(B+C) credit | — | CLOSED_FALSE + cooldown (V1 settles) |
| appeal → FETCH_ERROR, V1 ALLOW | +C credit, B locked | +A credit (appeal stake only) | — | LIVE + cooldown (V1 settles) |
| expire (OPEN/LIVE, no open round) | +B credit | — | — | EXPIRED |
| withdraw | credit paid out, zeroed before transfer | same | — | — |

Policy grace: at verify, a policy violation shares the 3-attempt
inconclusive budget (fix the redirect or cancel-refund; persisting
to the 3rd attempt forfeits). In a challenge, a policy provisional
is CLAIM_FALSE but only becomes final after the 300s appeal window
or a second CLAIM_FALSE on appeal — the appeal window is the grace.

## Pool beneficiary

Verify-time forfeits go to a **permanent protocol reserve with no
beneficiary and no withdrawal path** (burned-to-pool). Rationale:
any withdrawable pool needs an owner/operator key, which would
make forfeiture a revenue stream for whoever holds it and break
the trustless-sink property; a sink keeps the penalty purely
deterrent. It is not redistributed to challengers (that would pay
bounties for verify-time mistakes nobody challenged).
`get_pool_stats()` / `get_stats()` expose `pool_wei`,
`pool_forfeitures`, `pool_beneficiary`, `pool_withdrawable=false`.

## Fetch policy

Enforced where the contract can: https only; no credentials, IP
literals, localhost/`.local`/`.internal` or dotless hosts; body
cap 256 KiB; strict UTF-8; only HTTP 200 can ALLOW/CLAIM_FALSE;
Fixed reason
codes: `QUOTE_FOUND`, `QUOTE_ABSENT`, `NETWORK_ERROR`, `HTTP_STATUS`, `REDIRECT`,
`EMPTY_BODY`, `OVERSIZED_BODY`, `INVALID_UTF8`. Validators must
agree on verdict, category, reason code, HTTP status and the
normalized **visible-text SHA-256** for every outcome; the raw
body SHA-256 is recorded as evidence only and is not
consensus-critical, so comment/whitespace/markup churn that
leaves visible text unchanged does not split validators. Every judgement records fetch
evidence on the position (timestamp, status category/code, final
requested URL, body SHA-256, quote SHA-256, reason_code; last 20 kept in
`evidence_history`). Probe run 28/12/2026 (Studionet, Gau wallet, probe
0x255Fd7AbA920E2bFdCae99b523C2D595158f21fF, docs/probe-results.json):
response exposes only body/headers/status; status is real (200/404);
redirects are followed invisibly (httpbin redirect to example.com
returned 200 + target body, no final_url/url attribute); oversized
300000-byte body returned whole; invalid host raises. Therefore a
claim binds to the content served for the URL after redirects and
the submitter bears redirect risk; there is no policy-violation
category. Evidence records the requested URL.

Conservation `deposited == held + pool + credits + withdrawn` is
asserted on every money write, exact integer wei, no tolerance.

## Second wallet for challenge

Self-challenge is rejected, so the demo needs a second wallet.
An existing second testnet wallet was used for the on-chain challenge/appeal demo; no AI-created wallet or key is used anywhere in this package.

## Layout

- `contracts/PageBond.py` — intelligent contract (py-genlayer)
- `tests/` — stub runtime + 52 unit/adversarial tests
- `archive/v3.0/` — pre-v3.1 baseline + MANIFEST.md hashes
- `web/index.html` — single-file app, sidebar, MetaMask signing via
  genlayer-js, live board; deployed Studionet contract, chain 61999
- `scripts/probe_fetch.py` — pre-deploy fetch-surface probe

## Run tests

```
python3 tests/test_pagebond.py
```

## Network

GenLayer Studionet chain **61999** (`0xf22f`, verified via `eth_chainId` on https://studio.genlayer.com/api and SDK `chains.studionet`); 4221 is Clarke/Bradbury/Asimov, not Studionet. Live app: https://bearbaba.github.io/PAGEBOND/ · Demo video: https://bearbaba.github.io/PAGEBOND/docs/demo-final.mp4

## Internal Studionet deploy evidence (28/12/2026)
- Contract `0x9dB4fc9f80159fAF5D7eaba0042457eAD617AE73`, protocol `pagebond-v3.1`, Gau testnet wallet only, internal only, not submitted to Portal.
- Deploy tx `0x7aa4460a36a7d0277bc5c07eabd80e6e84b705eecb9a6005fb871a701f7bcf9c` FINISHED_WITH_RETURN (finalized receipt).
- ALLOW lifecycle: create `0x7d9d857e4e1d124f9a119e624ce3148dd8fbf6d9ac12f6d0fa30d6badbb2bec3`, verify `0x52fd545cc9ac35cc1a8f7aafa487929f309ea684baaaaca2de4a3e17ab5a5b94` (QUOTE_FOUND, LIVE), expire `0xdea18b89f14a8449f4efad1ea111186dca7d486eac8b308c72ef48b0cc25e8af`, withdraw `0xb5c10261c4a133b8049f356dea3559b449750d9b3c21a56fc0c3d6a7ebecf704`.
- FETCH_ERROR lifecycle: create `0x3f90b4e9d648d3ad01998aedd80466a9e62f20b6f4a17fad8a9653de2e1312d3` (recovered from explorer + RPC calldata/nonce 704), verify `0xc0db0da0ad8d39957427924e275903c8b490119aabe7d63e7119d5ff3a34017e` (HTTP_STATUS 404, stayed OPEN, no slash), cancel `0xe20fa397c99126b4543bbe8418d499a811802edf8c4a32f6ff5ae526e0e3ac7b`, withdraw `0x0025f115ddf0b4ff34e60a74ab8a6abfb093392ae1710b8f44d301852f018772`.
- Challenge/appeal: create `0xb6611c373a9ab4c835a38ed49120f4a96c90ffc596c1811204e782e96e01e7c0`, verify `0x1ec7340d12488211b8bc2e943c2cbcd42b88694904c05feb827b41ac68a0cf79`, challenge C==B `0x3b587bdf2f7ce9ec0541d10553a37b086e84f5fe323cb7f62dfe27c066ac1c9a` → PENDING provisional ALLOW, appeal A=B+C `0x0735dcc9f04f687b2aa64daf62715f5def092cc696e5e480d60337a57886a4c1` → ALLOW settled, owner credited C+A=0.3 GEN, withdraw `0x1d5389fa71120def165165bdfdc91d8aa1bea49538f3c187a612fb472d0457cb`.
- CLAIM_FALSE: create `0x0325d44b3f6de39d758fe2118d4a8fe110f4cf35fac1b8b9e43ba3edefc3e1de`, verify `0xd6e6694b370d10ed41fed32811eb5cad9d2adf6db74df793fc18e636b8e24edc` → FORFEITED, pool 0.1 GEN.
- Final stats: deposited 0.7 GEN, withdrawn 0.5 GEN, held 0.1 GEN, pool 0.1 GEN, credits 0, conserved=true, residual 0. Full record: `docs/demo-results.json`, `docs/challenge-results.json`.
- Demo video (90s): https://bearbaba.github.io/PAGEBOND/docs/demo-final.mp4

### Cashflow reconciliation (GEN)
| Deposited | Withdrawn | Held | Pool | Credits | Residual |
|---:|---:|---:|---:|---:|---:|
| 0.7 | 0.5 | 0.1 | 0.1 | 0 | 0.7 − 0.5 − 0.1 − 0.1 − 0 = 0 |

## Web signing E2E (01/01/2027)
- App enforces Studionet 61999 (`wallet_switchEthereumChain`, add-chain fallback), estimates fees via genlayer-js 2.2.1 `estimateTransactionFeesForWrite`, passes nested `fees`, and waits for FINALIZED receipt. Board reads without a wallet.
- Real form E2E (injected EIP-1193 provider, existing Gau testnet wallet, provider started on chain 1 and was switched to 61999): create `0x5df4cbc0…6821`, cancel `0xe238f518…ebf5`, withdraw `0x289cb0be…4b9` — all FINALIZED. Full record: `docs/web-e2e-2027-01-01.json`. Honest limit: this proves the form/provider/ABI/fee path, not a human clicking the MetaMask extension UI.
