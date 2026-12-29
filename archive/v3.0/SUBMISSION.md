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

## Evidence list (to attach after deploy — none claimed yet)

- [ ] Contract address + explorer link (testnet, chain 4221 context)
- [ ] TX: create + verify ALLOW → LIVE (finalized)
- [ ] TX: create + verify CLAIM_FALSE → FORFEITED to pool (finalized)
- [ ] TX: verify FETCH_ERROR retry / refund-cancel path
- [ ] TX: challenge C == B from second wallet → PENDING provisional
- [ ] TX: appeal by provisional loser at A = B + C → final settlement
- [ ] TX: settle after appeal window (separate round)
- [ ] TX: expire → bond credited; withdraw → GEN received
- [ ] Web app URL (Vercel), sidebar, MetaMask signing, live board
      reading the deployed contract (no mock state)
- [ ] Demo video: real screen recording of the live flow, <2 min,
      no AI video/voice
- [ ] Repo link: contract, 46 passing tests, README, SECURITY
- [x] Fetch probe results recorded 28/12/2026
      (docs/probe-results.json, probe 0x255Fd7Ab…21fF)

## Pre-submit gates

- Claude re-score ≥9.7 after ChatGPT adversarial fixes (v2).
- Every evidence link opened and checked against explorer state.
- No field already filled by Pham overwritten; form re-read after save.
