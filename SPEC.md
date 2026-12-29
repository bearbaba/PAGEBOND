# PAGEBOND — frozen spec for Claude gate (28/12/2026)

Pham order: new GenLayer Portal project, Claude + ChatGPT divide work, gate 9.7/10.
Claude decision: Projects slot (not Intelligent Contracts), idea PAGEBOND.

## Problem
Docs/API links rot silently: a page moves, a claim in docs stops being true, and nobody
is paid to notice. PAGEBOND makes link integrity an economic game: the submitter bonds
testnet GEN that a URL still says what they claim; anyone can challenge; the contract
fetches the live page and judges; loser forfeits bond, winner recovers.

## Mechanism (originality vs prior submissions)
Prior Pham submissions fetch web evidence and judge (court/registry family). PAGEBOND's
difference is the bond/challenge/appeal economics around a *standing claim*, not the fetch:
- A claim is a live position with money at risk over time, not a one-shot verdict.
- Challenge is permissionless and bonded; a failed challenge pays the submitter.
- Appeal re-fetches and re-judges once; appeal bond is larger; loser pays both.
- Unchallenged claims expire and the bond returns — liveness is rewarded, not just truth.

## State machine
1. OPEN: submitter posts (url, claim_text, bond >= MIN_BOND). Contract fetches URL,
   validators judge claim vs page -> verdict ALLOW (claim holds) or BLOCK (claim false).
   - BLOCK at open: bond forfeited to treasury pool, claim closed as REJECTED.
   - ALLOW at open: claim becomes LIVE, bond locked until expiry or challenge resolves.
2. LIVE: anyone may CHALLENGE with challenge_bond >= bond. Contract re-fetches URL,
   re-judges.
   - Claim still holds: challenger forfeits challenge_bond to submitter; claim stays LIVE.
   - Claim now false: submitter forfeits bond to challenger; claim CLOSED_FALSE.
3. APPEAL: losing side of a challenge may appeal once with appeal_bond = 2x bond.
   Contract re-fetches, re-judges with stricter rubric (exact quote required).
   - Appeal wins: all bonds returned to appellant + opponent bond to appellant.
   - Appeal loses: appeal_bond forfeited to opponent.
4. EXPIRE: LIVE claim past expiry with no open challenge: submitter recovers bond
   (+ any forfeited challenge bonds already credited). Claim CLOSED_TRUE.

## Verdict rubric (exact-match, no tolerance on money paths)
- ALLOW only if fetched page text contains the claim's key phrase verbatim OR validators
  agree the page states the claim in substance with a quoted excerpt.
- Fetch failure / non-200 / empty page = BLOCK (fail-closed), never ALLOW.
- Redirect to a different domain = BLOCK unless claim explicitly allows the target domain.
- Money moves only on exact verdict enum; no partial slash, no bps tolerance.

## Anti-gaming
- Self-challenge: submitter challenging own claim nets zero minus fees; contract rejects
  challenger == submitter.
- Page flip-flop: verdict binds to fetch timestamp + content hash recorded on-chain;
  appeal re-fetch must be later than challenge fetch.
- Spam claims: MIN_BOND + one LIVE claim per (submitter, url) pair.
- Sybil challenge farming: challenge bond >= claim bond makes griefing cost real testnet GEN.

## Evidence plan (Projects slot)
- Contract deployed on GenLayer testnet, explorer link, real TXs: open ALLOW, open BLOCK,
  challenge win, challenge lose, appeal, expire/recover — each FINALIZED.
- Web app on Vercel: sidebar, connect wallet, sign real testnet transactions, live claim
  board reading contract state.
- Video: real screen recording of live flow under 2 minutes, no AI video/voice.
- Repo with tests: state transitions, bond accounting invariant
  (locked + credited + forfeited = deposited), fail-closed fetch, exact-match verdict.

## 9.7 gate checklist (Claude scores, ChatGPT attacks)
- Mechanism originality vs court/registry family: bond economics standing claim.
- Live fetch proven on real URL in demo + TX evidence.
- Bond recover/forfeit visible in UI and explorer.
- UI matches deployed contract (no mock state).
- Tests cover every transition + adversarial cases (self-challenge, flip-flop, fetch fail).
Below 9.7 on Claude re-score: do not submit.

## Division of work (Claude decision)
- Claude: idea gate, freeze spec, re-score 9.7 before submit.
- Muse: contract + web + tests + deploy + video + Portal submission package.
- ChatGPT: adversarial review of bond/challenge/appeal economics, find ALLOW/BLOCK bypasses,
  list every deduction a steward would make. No redesign.
- Pham: final wallet signing / submission approval only.
No real money, no new wallet, no Agent #197 credentials.

## Revision v2 — ChatGPT adversarial review fixes (28/12/2026, 7.3 -> gate 9.7)
Supersedes the state machine / rubric above where they conflict:
- Three outcomes ALLOW / CLAIM_FALSE / FETCH_ERROR. Only CLAIM_FALSE
  slashes. FETCH_ERROR inconclusive: verify max 3 attempts then
  refund-cancel; challenge/appeal fetch error voids the round, all
  stakes refunded via credits, 24h cooldown. Domain mismatch /
  300s appeal window in a challenge round.
- Challenge bond C == B exact (cap = floor = B). Appeal bond
  A == B + C for either appellant (symmetric to contested pot).
- 24h cooldown after each settled/voided round; max 10 settled
  rounds per position.
- Expiry boundary: challenge strictly before expiry; PENDING round
  crossing expiry resolves by round rules; expire only with no open
  round; settle precedence over expire.
- Canonical URL tightened (percent-decode unreserved, dot segments,
  IDN reject/punycode, query sorted with duplicates). Quote min 24
  chars / 4 words, visible-text only (script/style/comments/
  metadata/hidden stripped), exact normalization spec.
- Fetch policy + fixed reason-code table; evidence recorded per
  verdict (timestamp, status category, final URL, body/quote hash,
  reason_code).
- Pool = permanent protocol reserve, no beneficiary, no withdrawal
  (burned-to-pool), stats view. Full payout table in README.
- Tests: 46 passing (fetch-error refunds, C cap, symmetric appeal,
  cooldown, expiry race, canonical bypasses, hidden quote, quote
  minimums, evidence, pool). No deploy/sign/wallet in this revision.

## Revision v3.1 — Claude P0 fixes (28/12/2026)
Baseline archived in `archive/v3.0/` with MANIFEST.md SHA-256
(note: archived files self-label `pagebond-v2`, 46 tests; no
230-test package was present). Protocol id `pagebond-v3.1`.
- P0-01 appeal FETCH_ERROR: refund appeal stake A only, settle
  first verdict V1 in both CLAIM_FALSE (challenger B+C,
  CLOSED_FALSE) and ALLOW (owner +C, B locked, LIVE) cases;
  round counts settled + cooldown, never void.
- P0-02 cooldown 24h (24h-1s rejected, exactly 24h allowed),
  cap 10 settled rounds (11th rejected); FETCH_ERROR challenge
  rounds do not consume the settled cap; `total_challenges`
  counter (position + stats) counts every valid challenge.
- P0-03 three failed verifies -> ABORTED, owner refunded
  exactly once; verify CLAIM_FALSE forfeits to pool, no refund;
  OPEN owner exit via cancel refunds B.
- P0-04 raw body SHA-256 recorded as evidence, not
  consensus-critical; validators must agree on verdict/category/
  reason/HTTP status/normalized visible-text SHA-256 on all
  outcomes. Differing visible text or outcome/status rejected;
  comment/whitespace-only churn accepted.
- P0-05 withdraw does no fetch/nondet work, zero-amount transfer
  guard, credit zeroed before async transfer, transfer revert
  restores the credit in full.
- Tests: 52 passing locally. Not deployed, not submitted.
