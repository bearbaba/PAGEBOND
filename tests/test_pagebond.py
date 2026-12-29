"""PAGEBOND unit + adversarial tests. Run: python3 -m pytest tests -q
or python3 tests/test_pagebond.py (unittest)."""
import importlib.util
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import stub_genlayer as stub

gl = stub.install()
_spec = importlib.util.spec_from_file_location(
    "PageBond",
    os.path.join(os.path.dirname(__file__), "..", "contracts", "PageBond.py"))
pb = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(pb)

OWNER = "0x" + "1" * 40
CHALLENGER = "0x" + "2" * 40
THIRD = "0x" + "3" * 40
GEN = 10 ** 18
BOND = GEN // 2                     # 0.5 GEN
URL = "https://example.com/docs/page"
QUOTE = "the api returns 200 on success"
GOOD = b"<html><body><p>the api returns <b>200</b> on success</p></body></html>"
BAD = b"<html><body><p>the api returns 500 on failure</p></body></html>"
T0 = 1_800_000_000


class PageBondTest(unittest.TestCase):
    def setUp(self):
        self.c = pb.PageBond()
        self.c.positions = pb.TreeMap()
        self.c.credits = pb.TreeMap()
        self.c.active_index = pb.TreeMap()
        self.c.meta = pb.TreeMap()
        pb._Payee.transfers = []
        pb._Payee.on_transfer = None
        gl.nondet.web.responses = []

    # helpers ------------------------------------------------------------
    def as_user(self, who, value=0, now=T0):
        stub.set_sender(gl, who, value=value, now=now)

    def create(self, pid="p1", url=URL, quote=QUOTE, bond=BOND,
               lifetime=86400, now=T0, who=OWNER):
        self.as_user(who, value=bond, now=now)
        self.c.create(pid, url, quote, lifetime)

    def live(self, pid="p1", **kw):
        self.create(pid=pid, **kw)
        stub.queue_pages(gl, GOOD)
        self.as_user(OWNER, now=T0 + 10)
        self.c.verify(pid)
        self.assertEqual(self.pos(pid)["state"], "LIVE")

    def pos(self, pid="p1"):
        return json.loads(self.c.get_position(pid))

    def credit(self, who):
        return int(self.c.get_credit(who))

    def stats(self):
        return json.loads(self.c.get_stats())

    def assertConserved(self):
        s = self.stats()
        self.assertTrue(s["conserved"], s)
        self.assertEqual(
            s["total_deposited_wei"],
            s["total_held_wei"] + s["pool_wei"]
            + s["total_credits_wei"] + s["total_withdrawn_wei"])

    def challenge(self, page, stake=BOND, now=T0 + 100, pid="p1",
                  who=CHALLENGER):
        stub.queue_pages(gl, page)
        self.as_user(who, value=stake, now=now)
        self.c.challenge(pid)

    # create / cancel / verify ------------------------------------------
    def test_create_open_and_conservation(self):
        self.create()
        p = self.pos()
        self.assertEqual(p["state"], "OPEN")
        self.assertEqual(p["held_wei"], BOND)
        self.assertConserved()

    def test_bond_bounds(self):
        for bad in (GEN // 20, 6 * GEN, 0):
            with self.assertRaises(pb.gl.vm.UserError):
                self.create(pid="x" + str(bad), bond=bad)

    def test_https_only_and_host_rules(self):
        for bad in ("http://example.com/a", "https://localhost/a",
                    "https://127.0.0.1/a", "https://user@example.com/a",
                    "https://example/a", "https://exa mple.com/a"):
            with self.assertRaises(pb.gl.vm.UserError, msg=bad):
                self.create(pid="u", url=bad)

    def test_one_active_per_owner_canonical_url(self):
        self.create()
        # same canonical URL via case, default port, fragment, slash
        with self.assertRaises(pb.gl.vm.UserError):
            self.create(pid="p2",
                        url="https://EXAMPLE.com:443/docs/page/#frag")
        # different owner may bond the same URL
        self.create(pid="p3", who=CHALLENGER)
        # after cancel the slot frees
        self.as_user(OWNER, now=T0 + 5)
        self.c.cancel("p1")
        self.create(pid="p4", now=T0 + 6)

    def test_cancel_refunds_and_terminal(self):
        self.create()
        self.as_user(CHALLENGER, now=T0 + 1)
        with self.assertRaises(pb.gl.vm.UserError):
            self.c.cancel("p1")
        self.as_user(OWNER, now=T0 + 2)
        self.c.cancel("p1")
        self.assertEqual(self.pos()["state"], "CANCELLED")
        self.assertEqual(self.credit(OWNER), BOND)
        with self.assertRaises(pb.gl.vm.UserError):
            self.c.cancel("p1")
        self.assertConserved()

    def test_verify_allow_live(self):
        self.live()
        self.assertEqual(self.pos()["final_reason"], "QUOTE_FOUND")
        self.assertConserved()

    def test_verify_block_forfeits_to_pool(self):
        self.create()
        stub.queue_pages(gl, BAD)
        self.as_user(OWNER, now=T0 + 10)
        self.c.verify("p1")
        p = self.pos()
        self.assertEqual(p["state"], "FORFEITED")
        self.assertEqual(p["final_reason"], "QUOTE_ABSENT")
        self.assertEqual(self.stats()["pool_wei"], BOND)
        self.assertEqual(self.credit(OWNER), 0)
        self.assertConserved()

    def test_verify_only_owner_and_once(self):
        self.create()
        stub.queue_pages(gl, GOOD)
        self.as_user(CHALLENGER, now=T0 + 1)
        with self.assertRaises(pb.gl.vm.UserError):
            self.c.verify("p1")
        self.live.__wrapped__ if hasattr(self.live, "__wrapped__") else None
        stub.queue_pages(gl, GOOD)
        self.as_user(OWNER, now=T0 + 2)
        self.c.verify("p1")
        stub.queue_pages(gl, GOOD)
        with self.assertRaises(pb.gl.vm.UserError):
            self.c.verify("p1")

    def test_quote_normalization_entities_tags_whitespace(self):
        self.create(quote="fish  &amp;\n chips   are great today now")
        stub.queue_pages(
            gl, b"<p>fish &amp; <i>chips</i> are\n great today now ok</p>")
        self.as_user(OWNER, now=T0 + 1)
        self.c.verify("p1")
        self.assertEqual(self.pos()["state"], "LIVE")

    def test_quote_case_sensitive_verbatim(self):
        self.create()
        stub.queue_pages(gl, b"THE API RETURNS 200 ON SUCCESS")
        self.as_user(OWNER, now=T0 + 1)
        self.c.verify("p1")
        self.assertEqual(self.pos()["state"], "FORFEITED")

    def test_short_quote_rejected(self):
        with self.assertRaises(pb.gl.vm.UserError):
            self.create(quote="hi")

    # fetch fail-closed ---------------------------------------------------
    def test_fetch_fail_closed_reasons(self):
        cases = [
            (ConnectionError("down"), "NETWORK_ERROR"),
            (stub.WebResponse(b"nope", status=404), "HTTP_STATUS"),
            (stub.WebResponse(b"", status=301), "REDIRECT"),
            (stub.WebResponse(b"", status=200), "EMPTY_BODY"),
            (stub.WebResponse(b"   \n ", status=200), "EMPTY_BODY"),
            (stub.WebResponse(b"x" * (pb.MAX_BODY_BYTES + 1)), "OVERSIZED_BODY"),
            (stub.WebResponse(b"\xff\xfe invalid"), "INVALID_UTF8"),
        ]
        for i, (page, reason) in enumerate(cases):
            pid = "f" + str(i)
            self.create(pid=pid, url="https://example.com/p" + str(i))
            stub.queue_pages(gl, page)
            self.as_user(OWNER, now=T0 + 1)
            self.c.verify(pid)
            p = self.pos(pid)
            # FETCH_ERROR is inconclusive: still OPEN, no slash, retryable
            self.assertEqual(p["state"], "OPEN", reason)
            self.assertEqual(p["last_verdict"], "FETCH_ERROR")
            self.assertEqual(p["last_reason"], reason)
            self.assertEqual(p["verify_attempts"], 1)
            self.assertIn(reason, pb.FETCH_REASONS)
        self.assertEqual(self.stats()["pool_wei"], 0)
        self.assertConserved()

    def test_validator_disagreement_moves_no_money(self):
        self.create()
        gl.nondet.web.responses = [stub.WebResponse(GOOD),
                                   stub.WebResponse(BAD)]
        self.as_user(OWNER, now=T0 + 1)
        with self.assertRaises(pb.gl.vm.UserError):
            self.c.verify("p1")
        self.assertEqual(self.pos()["state"], "OPEN")
        self.assertEqual(self.stats()["pool_wei"], 0)

    # challenge / settle --------------------------------------------------
    def test_self_challenge_rejected(self):
        self.live()
        stub.queue_pages(gl, BAD)
        self.as_user(OWNER, value=BOND, now=T0 + 100)
        with self.assertRaises(pb.gl.vm.UserError):
            self.c.challenge("p1")

    def test_challenge_bond_exactly_b(self):
        self.live()
        for stake in (BOND - 1, BOND + 1, 2 * BOND, 0):
            stub.queue_pages(gl, BAD)
            self.as_user(CHALLENGER, value=stake, now=T0 + 100)
            with self.assertRaises(pb.gl.vm.UserError, msg=str(stake)):
                self.c.challenge("p1")
        self.assertEqual(self.pos()["state"], "LIVE")

    def test_challenge_allow_settle_pays_owner(self):
        self.live()
        self.challenge(GOOD)
        p = self.pos()
        self.assertEqual(p["state"], "PENDING")
        self.assertEqual(p["provisional_verdict"], "ALLOW")
        # settle too early rejected
        self.as_user(THIRD, now=T0 + 100 + 300)
        with self.assertRaises(pb.gl.vm.UserError):
            self.c.settle("p1")
        self.as_user(THIRD, now=T0 + 100 + 301)
        self.c.settle("p1")
        p = self.pos()
        self.assertEqual(p["state"], "LIVE")
        self.assertEqual(p["held_wei"], BOND)
        self.assertEqual(self.credit(OWNER), BOND)
        self.assertConserved()

    def test_challenge_block_settle_pays_challenger(self):
        self.live()
        self.challenge(BAD)
        self.as_user(THIRD, now=T0 + 401)
        self.c.settle("p1")
        p = self.pos()
        self.assertEqual(p["state"], "CLOSED_FALSE")
        self.assertEqual(self.credit(CHALLENGER), 2 * BOND)
        self.assertConserved()
        # active slot freed: owner may re-bond same URL
        self.create(pid="p2", now=T0 + 500)

    def test_challenge_after_expiry_rejected(self):
        self.live(lifetime=1000)
        stub.queue_pages(gl, BAD)
        self.as_user(CHALLENGER, value=BOND, now=T0 + 1000)
        with self.assertRaises(pb.gl.vm.UserError):
            self.c.challenge("p1")

    # appeal ---------------------------------------------------------------
    def test_appeal_owner_wins_gets_c_plus_a(self):
        self.live()
        self.challenge(BAD)                      # V1 CLAIM_FALSE, owner loses
        stub.queue_pages(gl, GOOD)               # fresh fetch: ALLOW
        self.as_user(OWNER, value=2 * BOND, now=T0 + 200)
        self.c.appeal("p1")
        p = self.pos()
        self.assertEqual(p["state"], "LIVE")
        self.assertEqual(p["held_wei"], BOND)
        self.assertEqual(self.credit(OWNER), BOND + 2 * BOND)
        self.assertConserved()

    def test_appeal_owner_loses_challenger_gets_b_c_a(self):
        self.live()
        self.challenge(BAD)
        stub.queue_pages(gl, BAD)
        self.as_user(OWNER, value=2 * BOND, now=T0 + 200)
        self.c.appeal("p1")
        self.assertEqual(self.pos()["state"], "CLOSED_FALSE")
        self.assertEqual(self.credit(CHALLENGER), BOND + BOND + 2 * BOND)
        self.assertConserved()

    def test_appeal_challenger_side(self):
        self.live()
        self.challenge(GOOD)                     # V1 ALLOW, challenger loses
        stub.queue_pages(gl, BAD)                # V2 CLAIM_FALSE
        # A = B + C = 2B, same as an owner appellant would pay
        self.as_user(CHALLENGER, value=BOND + BOND, now=T0 + 200)
        self.c.appeal("p1")
        self.assertEqual(self.pos()["state"], "CLOSED_FALSE")
        self.assertEqual(self.credit(CHALLENGER), 4 * BOND)
        self.assertConserved()

    def test_appeal_wrong_party_and_wrong_amount(self):
        self.live()
        self.challenge(BAD)
        stub.queue_pages(gl, GOOD)
        self.as_user(CHALLENGER, value=2 * BOND, now=T0 + 150)
        with self.assertRaises(pb.gl.vm.UserError):
            self.c.appeal("p1")                  # winner cannot appeal
        self.as_user(OWNER, value=2 * BOND - 1, now=T0 + 150)
        with self.assertRaises(pb.gl.vm.UserError):
            self.c.appeal("p1")                  # exact 2x required
        self.as_user(OWNER, value=2 * BOND + 1, now=T0 + 150)
        with self.assertRaises(pb.gl.vm.UserError):
            self.c.appeal("p1")

    def test_appeal_after_window_rejected(self):
        self.live()
        self.challenge(BAD)
        stub.queue_pages(gl, GOOD)
        self.as_user(OWNER, value=2 * BOND, now=T0 + 100 + 301)
        with self.assertRaises(pb.gl.vm.UserError):
            self.c.appeal("p1")
        # settle path still works
        self.as_user(THIRD, now=T0 + 402)
        self.c.settle("p1")
        self.assertEqual(self.pos()["state"], "CLOSED_FALSE")

    def test_double_appeal_same_round_rejected_new_round_allowed(self):
        self.live(lifetime=400000)
        self.challenge(BAD)
        stub.queue_pages(gl, GOOD)
        self.as_user(OWNER, value=2 * BOND, now=T0 + 200)
        self.c.appeal("p1")                      # back to LIVE
        with self.assertRaises(pb.gl.vm.UserError):
            self.as_user(OWNER, value=2 * BOND, now=T0 + 210)
            self.c.appeal("p1")                  # no longer PENDING
        # cooldown blocks an immediate re-challenge
        stub.queue_pages(gl, BAD)
        self.as_user(CHALLENGER, value=BOND, now=T0 + 300)
        with self.assertRaises(pb.gl.vm.UserError):
            self.c.challenge("p1")
        # after 24h a fresh round carries a fresh appeal right
        t2 = T0 + 200 + pb.CHALLENGE_COOLDOWN_SECS
        self.challenge(BAD, now=t2)
        stub.queue_pages(gl, GOOD)
        self.as_user(OWNER, value=2 * BOND, now=t2 + 100)
        self.c.appeal("p1")
        self.assertEqual(self.pos()["round"], 2)
        self.assertEqual(self.pos()["state"], "LIVE")
        self.assertConserved()

    # expire / withdraw -----------------------------------------------------
    def test_expire_live_and_open(self):
        self.live(lifetime=1000)
        self.as_user(THIRD, now=T0 + 999)
        with self.assertRaises(pb.gl.vm.UserError):
            self.c.expire("p1")
        self.as_user(THIRD, now=T0 + 1000)
        self.c.expire("p1")
        self.assertEqual(self.pos()["state"], "EXPIRED")
        self.assertEqual(self.credit(OWNER), BOND)
        self.create(pid="p2", url="https://example.com/other",
                    lifetime=60, now=T0)
        self.as_user(THIRD, now=T0 + 60)
        self.c.expire("p2")
        self.assertEqual(self.credit(OWNER), 2 * BOND)
        self.assertConserved()

    def test_expire_pending_rejected(self):
        self.live(lifetime=1000)
        self.challenge(BAD, now=T0 + 900)
        self.as_user(THIRD, now=T0 + 5000)
        with self.assertRaises(pb.gl.vm.UserError):
            self.c.expire("p1")
        self.as_user(THIRD, now=T0 + 5000)
        self.c.settle("p1")                      # settle still possible
        self.assertEqual(self.pos()["state"], "CLOSED_FALSE")

    def test_withdraw_zero_before_transfer(self):
        self.create()
        self.as_user(OWNER, now=T0 + 1)
        self.c.cancel("p1")
        seen = {}

        def hook(recipient, amount):
            seen["credit_during_transfer"] = self.credit(OWNER)
            # re-entrant withdraw must see empty credit
            self.as_user(OWNER, now=T0 + 2)
            try:
                self.c.withdraw()
                seen["reentrant"] = "paid twice"
            except pb.gl.vm.UserError:
                seen["reentrant"] = "rejected"

        pb._Payee.on_transfer = hook
        self.as_user(OWNER, now=T0 + 2)
        self.c.withdraw()
        self.assertEqual(seen["credit_during_transfer"], 0)
        self.assertEqual(seen["reentrant"], "rejected")
        self.assertEqual(pb._Payee.transfers, [(OWNER, BOND)])
        self.assertEqual(self.credit(OWNER), 0)
        with self.assertRaises(pb.gl.vm.UserError):
            self.c.withdraw()
        self.assertConserved()


    # ChatGPT adversarial fixes -----------------------------------------
    def test_verify_fetch_error_retry_then_allow(self):
        self.create()
        stub.queue_pages(gl, ConnectionError("down"))
        self.as_user(OWNER, now=T0 + 1); self.c.verify("p1")
        self.assertEqual(self.pos()["state"], "OPEN")
        stub.queue_pages(gl, GOOD)
        self.as_user(OWNER, now=T0 + 2); self.c.verify("p1")
        self.assertEqual(self.pos()["state"], "LIVE")
        self.assertEqual(self.pos()["verify_attempts"], 2)
        self.assertEqual(self.stats()["pool_wei"], 0)
        self.assertConserved()

    def test_verify_fetch_error_budget_exhausted_refunds(self):
        self.create()
        for i in range(pb.MAX_VERIFY_ATTEMPTS):
            stub.queue_pages(gl, stub.WebResponse(b"no", status=503))
            self.as_user(OWNER, now=T0 + 1 + i); self.c.verify("p1")
        p = self.pos()
        self.assertEqual(p["state"], "ABORTED")
        self.assertEqual(p["final_verdict"], "FETCH_ERROR")
        self.assertEqual(self.credit(OWNER), BOND)   # full refund, no slash
        self.assertEqual(self.stats()["pool_wei"], 0)
        self.assertConserved()

    def test_redirect_served_content_is_judged(self):
        # Probe 28/12/2026: runtime follows redirects invisibly, no
        # final_url. Claim binds to content served for the URL.
        self.create()
        stub.queue_pages(gl, stub.WebResponse(
            GOOD, final_url="https://evil.example.net/x"))
        self.as_user(OWNER, now=T0 + 1); self.c.verify("p1")
        p = self.pos()
        self.assertEqual(p["state"], "LIVE")
        self.assertEqual(p["last_requested_url"], URL)
        self.assertConserved()

    def test_exposed_3xx_is_fetch_error_then_recovers(self):
        self.create()
        stub.queue_pages(gl, stub.WebResponse(GOOD, status=302))
        self.as_user(OWNER, now=T0 + 1); self.c.verify("p1")
        self.assertEqual(self.pos()["last_reason"], "REDIRECT")
        self.assertEqual(self.pos()["state"], "OPEN")
        stub.queue_pages(gl, GOOD)
        self.as_user(OWNER, now=T0 + 2); self.c.verify("p1")
        self.assertEqual(self.pos()["state"], "LIVE")
        self.assertConserved()

    def test_challenge_fetch_error_voids_refunds_cooldown(self):
        self.live(lifetime=400000)
        self.challenge(ConnectionError("down"), now=T0 + 100)
        p = self.pos()
        self.assertEqual(p["state"], "LIVE")          # no PENDING, no winner
        self.assertEqual(p["held_wei"], BOND)         # B still locked
        self.assertEqual(p["void_rounds"], 1)
        self.assertEqual(p["settled_rounds"], 0)
        self.assertEqual(self.credit(CHALLENGER), BOND)  # C refunded
        self.assertEqual(self.credit(OWNER), 0)
        # cooldown: immediate re-challenge rejected, after 24h allowed
        stub.queue_pages(gl, BAD)
        self.as_user(CHALLENGER, value=BOND, now=T0 + 200)
        with self.assertRaises(pb.gl.vm.UserError):
            self.c.challenge("p1")
        self.challenge(BAD, now=T0 + 100 + pb.CHALLENGE_COOLDOWN_SECS)
        self.assertEqual(self.pos()["state"], "PENDING")
        self.assertConserved()

    def test_appeal_fetch_error_settles_v1_claim_false(self):
        # P0-01: V1 CLAIM_FALSE, appeal inconclusive -> refund A only,
        # settle V1: challenger B+C, position CLOSED_FALSE, settled.
        self.live(lifetime=400000)
        self.challenge(BAD)
        stub.queue_pages(gl, ConnectionError("down"))
        self.as_user(OWNER, value=2 * BOND, now=T0 + 200)
        self.c.appeal("p1")
        p = self.pos()
        self.assertEqual(p["state"], "CLOSED_FALSE")
        self.assertEqual(p["held_wei"], 0)
        self.assertEqual(p["final_verdict"], "CLAIM_FALSE")
        self.assertEqual(p["settled_rounds"], 1)
        self.assertEqual(p["void_rounds"], 0)
        self.assertEqual(self.credit(OWNER), 2 * BOND)       # A refunded
        self.assertEqual(self.credit(CHALLENGER), 2 * BOND)  # B+C
        self.assertConserved()

    def test_appeal_fetch_error_settles_v1_allow(self):
        # P0-01: V1 ALLOW, challenger appeals, inconclusive ->
        # refund A to challenger, settle V1: owner +C, B locked.
        self.live(lifetime=400000)
        self.challenge(GOOD)
        stub.queue_pages(gl, stub.WebResponse(b"", status=500))
        self.as_user(CHALLENGER, value=2 * BOND, now=T0 + 200)
        self.c.appeal("p1")
        p = self.pos()
        self.assertEqual(p["state"], "LIVE")
        self.assertEqual(p["held_wei"], BOND)
        self.assertEqual(p["final_verdict"], "ALLOW")
        self.assertEqual(p["settled_rounds"], 1)
        self.assertEqual(p["void_rounds"], 0)
        self.assertEqual(self.credit(CHALLENGER), 2 * BOND)  # A only
        self.assertEqual(self.credit(OWNER), BOND)           # C
        # cooldown from settlement applies
        stub.queue_pages(gl, BAD)
        self.as_user(CHALLENGER, value=BOND,
                     now=T0 + 200 + pb.CHALLENGE_COOLDOWN_SECS - 1)
        with self.assertRaises(pb.gl.vm.UserError):
            self.c.challenge("p1")
        self.assertConserved()

    def test_symmetric_appeal_amount_both_sides(self):
        # owner appellant: A == B + C; B + C - 1 and + 1 rejected
        self.live()
        self.challenge(BAD)
        for bad in (2 * BOND - 1, 2 * BOND + 1, BOND):
            stub.queue_pages(gl, GOOD)
            self.as_user(OWNER, value=bad, now=T0 + 150)
            with self.assertRaises(pb.gl.vm.UserError):
                self.c.appeal("p1")

    def test_cooldown_after_settled_allow(self):
        self.live(lifetime=400000)
        self.challenge(GOOD, now=T0 + 100)
        self.as_user(THIRD, now=T0 + 401); self.c.settle("p1")
        stub.queue_pages(gl, BAD)
        self.as_user(CHALLENGER, value=BOND, now=T0 + 402)
        with self.assertRaises(pb.gl.vm.UserError):
            self.c.challenge("p1")
        self.challenge(BAD, now=T0 + 401 + pb.CHALLENGE_COOLDOWN_SECS)
        self.assertEqual(self.pos()["state"], "PENDING")

    def test_expiry_race_pending_crossing_expiry(self):
        self.live(lifetime=1000)
        self.challenge(GOOD, now=T0 + 999)   # starts strictly before expiry
        # round crosses expiry: expire rejected, settle precedence
        self.as_user(THIRD, now=T0 + 5000)
        with self.assertRaises(pb.gl.vm.UserError):
            self.c.expire("p1")
        self.as_user(THIRD, now=T0 + 5000); self.c.settle("p1")
        p = self.pos()
        self.assertEqual(p["state"], "LIVE")
        self.assertEqual(self.credit(OWNER), BOND)     # C won
        # now past expiry: no new challenge, expire refunds B
        stub.queue_pages(gl, BAD)
        self.as_user(CHALLENGER, value=BOND,
                     now=T0 + 5000 + pb.CHALLENGE_COOLDOWN_SECS)
        with self.assertRaises(pb.gl.vm.UserError):
            self.c.challenge("p1")
        self.as_user(THIRD, now=T0 + 5001); self.c.expire("p1")
        self.assertEqual(self.credit(OWNER), 2 * BOND)
        self.assertConserved()

    def test_appeal_crossing_expiry_still_resolves(self):
        self.live(lifetime=1000)
        self.challenge(BAD, now=T0 + 900)
        stub.queue_pages(gl, GOOD)
        self.as_user(OWNER, value=2 * BOND, now=T0 + 1100)  # past expiry
        self.c.appeal("p1")
        self.assertEqual(self.pos()["state"], "LIVE")
        self.assertEqual(self.credit(OWNER), 3 * BOND)      # C + A

    def test_max_settled_rounds(self):
        self.live(lifetime=90 * 24 * 3600)
        now = T0 + 100
        for _ in range(pb.MAX_SETTLED_ROUNDS):
            self.challenge(GOOD, now=now)
            self.as_user(THIRD, now=now + 301); self.c.settle("p1")
            now = now + 301 + pb.CHALLENGE_COOLDOWN_SECS
        self.assertEqual(self.pos()["settled_rounds"], pb.MAX_SETTLED_ROUNDS)
        stub.queue_pages(gl, BAD)
        self.as_user(CHALLENGER, value=BOND, now=now)
        with self.assertRaises(pb.gl.vm.UserError):
            self.c.challenge("p1")
        self.assertConserved()

    def test_canonical_bypasses(self):
        self.create(url="https://example.com/~user/page?a=1&b=2")
        for dup in ("https://EXAMPLE.com:0443/%7euser/page/?b=2&a=1#x",
                    "https://example.com/x/../~user/page?a=1&b=2",
                    "https://example.com/%7Euser/%70age?a=1&b=2"):
            with self.assertRaises(pb.gl.vm.UserError, msg=dup):
                self.create(pid="d", url=dup)
        # query duplicates preserved and sorted: different multiset differs
        self.create(pid="q", url="https://example.com/~user/page?a=1&a=1&b=2")
        # non-default port is a different canonical URL
        self.create(pid="port", url="https://example.com:8443/~user/page?a=1&b=2")

    def test_canonical_rejects_idn_and_bad_forms(self):
        for bad in ("https://münchen.example/a",       # raw IDN
                    "https://exa_mple.com/a",
                    "https://example.com/%zz",
                    "https://example.com/a b",
                    "https://[::1]/a",
                    "https://0x7f.1/a",
                    "https://example.com:0/a",
                    "https://-bad.example.com/a"):
            with self.assertRaises(pb.gl.vm.UserError, msg=bad):
                self.create(pid="bad", url=bad)
        # punycode form is accepted
        self.create(pid="puny", url="https://xn--mnchen-3ya.example/a")

    def test_hidden_quote_never_allows(self):
        q = QUOTE.encode()
        bodies = [
            b"<html><head><title>" + q + b"</title></head><body>hi</body></html>",
            b"<body><!-- " + q + b" --><p>visible words here now</p></body>",
            b"<body><script>var x='" + q + b"';</script><p>hi there you</p></body>",
            b"<body><style>/* " + q + b" */</style><p>hi there you</p></body>",
            b'<body><meta name="d" content="' + q + b'"><p>hi there you</p></body>',
            b"<body><div hidden>" + q + b"</div><p>hi there you</p></body>",
            b'<body><div style="display:none">' + q + b"</div><p>hi</p></body>",
            b"<body><noscript>" + q + b"</noscript><p>hi there you</p></body>",
        ]
        for i, body in enumerate(bodies):
            pid = "h" + str(i)
            self.create(pid=pid, url="https://example.com/h" + str(i))
            stub.queue_pages(gl, body)
            self.as_user(OWNER, now=T0 + 1); self.c.verify(pid)
            p = self.pos(pid)
            self.assertEqual(p["state"], "FORFEITED", body[:60])
            self.assertEqual(p["final_reason"], "QUOTE_ABSENT")
        # same quote visible does allow
        self.create(pid="vis", url="https://example.com/vis")
        stub.queue_pages(gl, b"<body><p>" + q + b"</p></body>")
        self.as_user(OWNER, now=T0 + 1); self.c.verify("vis")
        self.assertEqual(self.pos("vis")["state"], "LIVE")

    def test_quote_min_length_and_words(self):
        for bad in ("short quote here ok",          # 19 chars
                    "one two three four five",      # 23 chars, 5 words
                    "averylongsinglewordquotehere",  # 1 word
                    "two words onlyyyyyyyyyyyyyyy"):  # 3 words, long
            with self.assertRaises(pb.gl.vm.UserError, msg=bad):
                self.create(pid="qq", quote=bad)
        self.create(pid="ok", quote="exactly twenty four chars!")  # 26/4

    def test_evidence_recorded_per_verdict(self):
        self.live()
        self.challenge(BAD, now=T0 + 100)
        p = self.pos()
        self.assertEqual(p["last_verdict"], "CLAIM_FALSE")
        self.assertEqual(p["last_fetch_at"], T0 + 100)
        self.assertEqual(p["last_status_category"], "2xx")
        self.assertTrue(p["last_body_sha256"])
        self.assertTrue(p["quote_sha256"])
        phases = [e["phase"] for e in p["evidence_history"]]
        self.assertEqual(phases, ["verify", "challenge"])
        ev = p["evidence_history"][-1]
        for key in ("fetched_at", "status_category", "requested_url",
                    "body_sha256", "quote_sha256", "reason_code"):
            self.assertIn(key, ev)

    def test_pool_beneficiary_defined_no_withdrawal(self):
        self.create()
        stub.queue_pages(gl, BAD)
        self.as_user(OWNER, now=T0 + 1); self.c.verify("p1")
        pool = json.loads(self.c.get_pool_stats())
        self.assertEqual(pool["pool_wei"], BOND)
        self.assertFalse(pool["pool_withdrawable"])
        self.assertIn("no owner withdrawal", pool["pool_beneficiary"])
        self.assertFalse(hasattr(self.c, "withdraw_pool"))
        self.assertFalse(hasattr(self.c, "sweep"))

    def test_views_and_pagination(self):
        for i in range(3):
            self.create(pid="v" + str(i),
                        url="https://example.com/v" + str(i))
        page = json.loads(self.c.get_positions(0, 2))
        self.assertEqual(len(page), 2)
        page2 = json.loads(self.c.get_positions(2, 50))
        self.assertEqual(len(page2), 1)
        self.assertEqual(self.c.get_position("nope"), "")
        self.assertEqual(self.c.get_protocol_version(), "pagebond-v3.1")


    # v3.1 P0 fixes -----------------------------------------------------
    def test_cooldown_exact_boundary(self):
        self.live(lifetime=400000)
        self.challenge(GOOD, now=T0 + 100)
        settle_at = T0 + 401
        self.as_user(THIRD, now=settle_at); self.c.settle("p1")
        stub.queue_pages(gl, BAD)
        self.as_user(CHALLENGER, value=BOND,
                     now=settle_at + pb.CHALLENGE_COOLDOWN_SECS - 1)
        with self.assertRaises(pb.gl.vm.UserError):
            self.c.challenge("p1")          # 24h-1s rejected
        self.challenge(BAD, now=settle_at + pb.CHALLENGE_COOLDOWN_SECS)
        self.assertEqual(self.pos()["state"], "PENDING")  # exactly 24h ok
        self.assertEqual(self.pos()["total_challenges"], 2)
        self.assertEqual(self.stats()["total_challenges"], 2)

    def test_void_rounds_do_not_consume_settled_cap(self):
        self.live(lifetime=90 * 24 * 3600)
        now = T0 + 100
        for _ in range(3):  # void rounds: counted, cap untouched
            self.challenge(ConnectionError("down"), now=now)
            now += pb.CHALLENGE_COOLDOWN_SECS
        p = self.pos()
        self.assertEqual((p["total_challenges"], p["void_rounds"],
                          p["settled_rounds"]), (3, 3, 0))
        for _ in range(pb.MAX_SETTLED_ROUNDS):
            self.challenge(GOOD, now=now)
            self.as_user(THIRD, now=now + 301); self.c.settle("p1")
            now = now + 301 + pb.CHALLENGE_COOLDOWN_SECS
        self.assertEqual(self.pos()["total_challenges"], 13)
        stub.queue_pages(gl, BAD)  # 11th settled round rejected
        self.as_user(CHALLENGER, value=BOND, now=now)
        with self.assertRaises(pb.gl.vm.UserError):
            self.c.challenge("p1")
        self.assertEqual(self.pos()["total_challenges"], 13)
        self.assertConserved()

    def test_aborted_refund_exactly_once_and_open_exit(self):
        self.create()
        for i in range(pb.MAX_VERIFY_ATTEMPTS):
            stub.queue_pages(gl, ConnectionError("down"))
            self.as_user(OWNER, now=T0 + 1 + i); self.c.verify("p1")
        self.assertEqual(self.pos()["state"], "ABORTED")
        self.assertEqual(self.credit(OWNER), BOND)
        for fn in (self.c.verify, self.c.cancel, self.c.expire):
            self.as_user(OWNER, now=T0 + 100000)
            with self.assertRaises(pb.gl.vm.UserError):
                fn("p1")
        self.assertEqual(self.credit(OWNER), BOND)  # refunded once only
        # OPEN exit after failed attempts refunds via cancel
        self.create(pid="p2", url="https://example.com/other", now=T0)
        stub.queue_pages(gl, ConnectionError("down"))
        self.as_user(OWNER, now=T0 + 1); self.c.verify("p2")
        self.as_user(OWNER, now=T0 + 2); self.c.cancel("p2")
        self.assertEqual(self.pos("p2")["state"], "CANCELLED")
        self.assertEqual(self.credit(OWNER), 2 * BOND)
        self.assertConserved()

    def test_claim_false_no_refund(self):
        self.create()
        stub.queue_pages(gl, BAD)
        self.as_user(OWNER, now=T0 + 1); self.c.verify("p1")
        self.assertEqual(self.pos()["state"], "FORFEITED")
        self.assertEqual(self.credit(OWNER), 0)
        self.assertEqual(self.stats()["pool_wei"], BOND)
        self.assertConserved()

    def test_validator_visible_hash_consensus(self):
        # comment/whitespace/markup churn: raw hash differs, visible
        # hash same -> accepted
        self.create()
        variant = (b"<html><!-- churn --><body>\n<p>  the api returns\n"
                   b"<b>200</b>   on success </p></body></html>")
        gl.nondet.web.responses = [stub.WebResponse(GOOD),
                                   stub.WebResponse(variant)]
        self.as_user(OWNER, now=T0 + 1); self.c.verify("p1")
        self.assertEqual(self.pos()["state"], "LIVE")
        ev = self.pos()["evidence_history"][-1]
        self.assertTrue(ev["visible_text_sha256"])
        self.assertTrue(ev["body_sha256"])
        # differing visible text, same ALLOW outcome -> rejected
        self.create(pid="p2", url="https://example.com/other", now=T0)
        gl.nondet.web.responses = [
            stub.WebResponse(GOOD),
            stub.WebResponse(GOOD + b"<p>extra visible words</p>")]
        self.as_user(OWNER, now=T0 + 2)
        with self.assertRaises(pb.gl.vm.UserError):
            self.c.verify("p2")
        self.assertEqual(self.pos("p2")["state"], "OPEN")
        # differing status on FETCH_ERROR -> rejected
        self.create(pid="p3", url="https://example.com/third", now=T0)
        gl.nondet.web.responses = [stub.WebResponse(b"no", status=404),
                                   stub.WebResponse(b"no", status=500)]
        self.as_user(OWNER, now=T0 + 3)
        with self.assertRaises(pb.gl.vm.UserError):
            self.c.verify("p3")
        # same status + same visible text, raw churn -> accepted
        gl.nondet.web.responses = [
            stub.WebResponse(b"<p>gone</p>", status=404),
            stub.WebResponse(b"<!--x--><p> gone </p>", status=404)]
        self.as_user(OWNER, now=T0 + 4); self.c.verify("p3")
        self.assertEqual(self.pos("p3")["last_reason"], "HTTP_STATUS")
        self.assertConserved()

    def test_withdraw_no_fetch_zero_guard_revert_restores(self):
        self.create()
        self.as_user(OWNER, now=T0 + 1); self.c.cancel("p1")
        pb._send_gen(pb.Address(OWNER), 0)   # zero guard: no transfer
        self.assertEqual(pb._Payee.transfers, [])
        # transfer revert keeps the credit, retry succeeds
        def boom(recipient, amount):
            raise RuntimeError("transfer reverted")
        pb._Payee.on_transfer = boom
        gl.nondet.web.responses = []         # any fetch would explode
        self.as_user(OWNER, now=T0 + 2)
        with self.assertRaises(RuntimeError):
            self.c.withdraw()
        self.assertEqual(self.credit(OWNER), BOND)
        self.assertEqual(self.stats()["total_withdrawn_wei"], 0)
        pb._Payee.on_transfer = None
        pb._Payee.transfers = []
        self.as_user(OWNER, now=T0 + 3); self.c.withdraw()
        self.assertEqual(pb._Payee.transfers, [(OWNER, BOND)])
        self.assertEqual(self.credit(OWNER), 0)
        self.assertConserved()


if __name__ == "__main__":
    unittest.main(verbosity=2)
