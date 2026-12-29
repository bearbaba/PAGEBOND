# PAGEBOND — Portal Projects submission draft

## Description (<950 chars)

PAGEBOND turns link rot into an economic game. An owner bonds
0.1–5 testnet GEN that a live https page contains a verbatim quote
in its visible text. Validators fetch in consensus and judge
deterministically — no LLM. Three outcomes: ALLOW (quote found),
CLAIM_FALSE (page read, quote absent —
the only outcome that slashes), FETCH_ERROR (inconclusive, never
slashes: bounded verify retries then refund; challenge/appeal
rounds void with all stakes refunded). Anyone may challenge with
C == B exactly; the provisional loser may appeal once within
300s at A = B + C, symmetric for either side. 24h cooldown per
round, max 10 settled rounds, expiry-boundary state machine,
canonical-URL and hidden-quote defenses, per-verdict fetch
evidence, exact-wei conservation, pull-payment withdrawals.
Verify forfeits go to a permanent pool with no beneficiary and
no withdrawal path.

## Evidence list (Studionet deploy done 28/12/2026; Portal not submitted)

- [x] Contract `0x9dB4fc9f80159fAF5D7eaba0042457eAD617AE73` Studionet; deployed source SHA-256 `c1abd2fd535771802f402d4b71cbca238ea9a89877e146539cebc8571f0332f9` == local `contracts/PageBond.py` stripped (local file SHA `125fbc9cef60f1bfe03b030644baa419a7d59a09b5610b80c1b2165e2ee9d9fe`, diff = trailing newline only; `docs/source-verification.json`, reproduce `scripts/verify_source.py`)
- [x] TX create+verify ALLOW→LIVE, expire, withdraw (below)
- [ ] TX: create + verify CLAIM_FALSE → FORFEITED to pool (finalized)
- [x] TX verify FETCH_ERROR (404) → cancel → refund withdraw (below); retry/ABORTED unit-tested only
- [ ] TX: challenge C == B from second wallet → PENDING provisional
- [ ] TX: appeal by provisional loser at A = B + C → final settlement
- [ ] TX: settle after appeal window (separate round)
- [x] TX expire→credit, withdraw→0.1 GEN received (below)
- [~] Web `web/index.html`: sidebar, MetaMask connect/sign wired to deployed contract + evidence table; screenshot `docs/web-screenshot.png`. NOT yet hosted on Vercel; live board read needs wallet connect in browser (unverified end-to-end)
- [~] Demo script `docs/DEMO-SCRIPT.md` (<2 min) + frame draft `docs/demo-draft.mp4`; final real screen recording with Pham signing still needed
- [~] Local package: contract, 52/52 tests pass, README/SECURITY; public repo link not yet created
- [x] Fetch probe results recorded 28/12/2026
      (docs/probe-results.json, probe 0x255Fd7Ab…21fF)

## Pre-submit gates

- Claude re-score ≥9.7 after ChatGPT adversarial fixes (v2).
- Every evidence link opened and checked against explorer state.
- No field already filled by Pham overwritten; form re-read after save.

## Internal Studionet evidence (28/12/2026, not submitted)
Contract `0x9dB4fc9f80159fAF5D7eaba0042457eAD617AE73` (pagebond-v3.1). Finalized txs: deploy `0x7aa4460a36a7d0277bc5c07eabd80e6e84b705eecb9a6005fb871a701f7bcf9c`; ALLOW create/verify/expire/withdraw `0x7d9d857e4e1d124f9a119e624ce3148dd8fbf6d9ac12f6d0fa30d6badbb2bec3` / `0x52fd545cc9ac35cc1a8f7aafa487929f309ea684baaaaca2de4a3e17ab5a5b94` / `0xdea18b89f14a8449f4efad1ea111186dca7d486eac8b308c72ef48b0cc25e8af` / `0xb5c10261c4a133b8049f356dea3559b449750d9b3c21a56fc0c3d6a7ebecf704`; FETCH_ERROR verify/cancel/withdraw `0xc0db0da0ad8d39957427924e275903c8b490119aabe7d63e7119d5ff3a34017e` / `0xe20fa397c99126b4543bbe8418d499a811802edf8c4a32f6ff5ae526e0e3ac7b` / `0x0025f115ddf0b4ff34e60a74ab8a6abfb093392ae1710b8f44d301852f018772`. Stats conserved, deposited=withdrawn=0.2 GEN, held/credits/pool=0. Details `docs/demo-results.json`. Challenge/appeal on-chain pending second wallet; Portal submission not done.


## Limitations (must stay in submission, do not hide)
- Challenge/appeal/CLAIM_FALSE-forfeiture are implemented + unit-tested
  but NOT exercised on-chain: they require a second wallet
  (self-challenge rejected by design). Pham creates/funds that wallet
  himself (testnet faucet); no wallet was created by Muse, Agent #197
  credentials not used, no real money spent.
- Redirects are followed invisibly by the runtime (probe 28/12/2026):
  claim binds to content served for the requested URL; submitter bears
  redirect risk. Cloaking/flip-flop by page owner is a known residual.
- Web not yet on Vercel; board read/signing not yet verified in a real
  MetaMask session. Demo video final cut pending Pham recording.
- Studionet only; stats conserved (deposited=withdrawn=0.20 GEN,
  held/credits/pool=0) — testnet evidence, not traction or revenue.
