# PAGEBOND demo video script (<2 min, real screen recording, no AI video/voice)

Target 100–110s. Record real browser (web/index.html deployed URL) + terminal.
Cut waiting for finalization; show tx hash on screen before/after each cut.
Do NOT claim challenge/appeal on-chain — state the second-wallet limitation.

| Time | Screen | Say / show |
|---|---|---|
| 0:00–0:12 | Web hero + sidebar | "PAGEBOND: bond testnet GEN that a live page still contains an exact quote. Contract 0x9dB4…AE73 on Studionet." |
| 0:12–0:30 | Evidence table | Deploy + ALLOW txs; source SHA-256 c1abd2fd… matches local PageBond.py (docs/source-verification.json). |
| 0:30–0:55 | Connect MetaMask, Refresh board | Live board reads get_positions/get_stats; stats conserved, deposited=withdrawn=0.20 GEN. |
| 0:55–1:20 | Bond a claim form (prefilled example.com) | Sign create() 0.1 GEN, then verify(); cut to finalized ALLOW, QUOTE_FOUND, state LIVE. |
| 1:20–1:40 | Evidence FETCH_ERROR rows | 404 verify = FETCH_ERROR, inconclusive, never slashes; cancel + withdraw refunded full bond. |
| 1:40–1:55 | Challenge card | "Challenge C=B and appeal A=B+C are implemented and unit-tested (52 tests); on-chain round needs a second wallet, which the owner creates — not shown yet." |
| 1:55–2:00 | Rules card | "Only CLAIM_FALSE slashes. Fetch errors never do." |

Final recording needs Pham's MetaMask signing on Studionet (testnet only).
`docs/demo-draft.mp4` is only a frame draft from real web/terminal captures
to check pacing — not the submission video.
