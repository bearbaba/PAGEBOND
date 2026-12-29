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
- [x] TX CLAIM_FALSE create `0x0325d44b3f6de39d758fe2118d4a8fe110f4cf35fac1b8b9e43ba3edefc3e1de` verify `0xd6e6694b370d10ed41fed32811eb5cad9d2adf6db74df793fc18e636b8e24edc` → FORFEITED, pool 0.1 GEN
- [x] TX verify FETCH_ERROR (404) → cancel → refund withdraw (below); retry/ABORTED unit-tested only
- [x] TX challenge C==B second existing testnet wallet `0x3b587bdf2f7ce9ec0541d10553a37b086e84f5fe323cb7f62dfe27c066ac1c9a` → PENDING provisional ALLOW
- [x] TX appeal A=B+C `0x0735dcc9f04f687b2aa64daf62715f5def092cc696e5e480d60337a57886a4c1` → ALLOW settled, owner credited C+A=0.3 GEN, withdraw `0x1d5389fa71120def165165bdfdc91d8aa1bea49538f3c187a612fb472d0457cb`
- [~] Settle-after-window unit-tested; appeal settlement exercised on-chain above
- [x] TX expire→credit, withdraw→0.1 GEN received (below)
- [~] Web `web/index.html`: sidebar, MetaMask connect/sign wired to deployed contract + evidence table; screenshot `docs/web-screenshot.png`. Live https://bearbaba.github.io/PAGEBOND/ (anonymous HTTP 200; board auto-loads 4 positions without MetaMask, headless-verified); MetaMask signing unverified end-to-end
- [x] Demo video https://bearbaba.github.io/PAGEBOND/docs/demo-final.mp4 90s (anonymous HTTP 200 video/mp4 verified, no GitHub login) from real web screenshot/evidence; script `docs/DEMO-SCRIPT.md`
- [~] Local package: contract, 52/52 tests pass, README/SECURITY; public repo https://github.com/bearbaba/PAGEBOND
- [x] Fetch probe results recorded 28/12/2026
      (docs/probe-results.json, probe 0x255Fd7Ab…21fF)

## Pre-submit gates

- Claude re-score ≥9.7 after ChatGPT adversarial fixes (v2).
- Every evidence link opened and checked against explorer state.
- No field already filled by Pham overwritten; form re-read after save.

## Internal Studionet evidence (28/12/2026, not submitted)
Contract `0x9dB4fc9f80159fAF5D7eaba0042457eAD617AE73` (pagebond-v3.1). Finalized txs: deploy `0x7aa4460a36a7d0277bc5c07eabd80e6e84b705eecb9a6005fb871a701f7bcf9c`; ALLOW create/verify/expire/withdraw `0x7d9d857e4e1d124f9a119e624ce3148dd8fbf6d9ac12f6d0fa30d6badbb2bec3` / `0x52fd545cc9ac35cc1a8f7aafa487929f309ea684baaaaca2de4a3e17ab5a5b94` / `0xdea18b89f14a8449f4efad1ea111186dca7d486eac8b308c72ef48b0cc25e8af` / `0xb5c10261c4a133b8049f356dea3559b449750d9b3c21a56fc0c3d6a7ebecf704`; FETCH_ERROR create/verify/cancel/withdraw `0x3f90b4e9d648d3ad01998aedd80466a9e62f20b6f4a17fad8a9653de2e1312d3` / `0xc0db0da0ad8d39957427924e275903c8b490119aabe7d63e7119d5ff3a34017e` / `0xe20fa397c99126b4543bbe8418d499a811802edf8c4a32f6ff5ae526e0e3ac7b` / `0x0025f115ddf0b4ff34e60a74ab8a6abfb093392ae1710b8f44d301852f018772`. Final stats deposited 0.7, withdrawn 0.5, held 0.1, pool 0.1 GEN, conserved=true, residual 0. Details `docs/demo-results.json`. Challenge/appeal/CLAIM_FALSE exercised on-chain (txs above); Portal submission not done.


## Limitations (must stay in submission, do not hide)
- Challenge/appeal/CLAIM_FALSE exercised on-chain 30/12/2026 with an
  existing second testnet wallet; no wallet created, Agent #197 not
  used, no real money. Final stats: deposited 0.7, withdrawn 0.5,
  held 0.1, pool 0.1 GEN, conserved=true.
- Redirects are followed invisibly by the runtime (probe 28/12/2026):
  claim binds to content served for the requested URL; submitter bears
  redirect risk. Cloaking/flip-flop by page owner is a known residual.
- Web live on GitHub Pages; MetaMask signing not yet verified in a real session.
- Studionet only; stats conserved (deposited 0.7, withdrawn 0.5, held 0.1, pool 0.1 GEN) — testnet evidence, not traction or revenue.
