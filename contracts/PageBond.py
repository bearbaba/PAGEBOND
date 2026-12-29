# v0.2.16
# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""PAGEBOND - bonded standing claims about live web pages.

An owner bonds testnet GEN that an https page contains a verbatim
quote in its *visible* text. There is NO LLM verdict anywhere in
this contract: validators fetch the page inside consensus
(gl.nondet.web.get) and the judgement is deterministic.

Three outcomes, and only one of them ever slashes:
  ALLOW        quote found verbatim in visible text.
  CLAIM_FALSE  page was read and the quote is absent, OR a policy
               violation (final URL on another host / non-https,
               Probe 28/12/2026 proved the runtime follows
               redirects invisibly and exposes no final_url, so a
               claim binds to the content served for the URL after
               redirects; the submitter bears redirect risk. Only CLAIM_FALSE moves a
               bond from one party to another / to the pool.
  FETCH_ERROR  inconclusive: network error, non-200, same-host or
               unknown-target redirect, empty/oversized body,
               invalid UTF-8. FETCH_ERROR never slashes anyone:
               verify retries are bounded (3 attempts, then the
               position is ABORTED and the bond refunded once), a
               challenge FETCH_ERROR voids that round (C refunded),
               and an appeal FETCH_ERROR refunds only the appeal
               stake A and settles the first verdict V1 (P0-01).

Bond symmetry (exact wei, no tolerance):
  B = owner bond, 0.1..5 GEN.
  C = challenge bond, C == B exactly (capped at B, floored at B).
  A = appeal bond, A == B + C == 2B for EITHER appellant, so the
      appeal stake is symmetric to the contested pot B + C.
One challenge round per position per 24h cooldown after a settled
or voided round; at most MAX_SETTLED_ROUNDS settled rounds per
position lifetime (void FETCH_ERROR rounds do not consume that cap
but each still triggers the cooldown).

Expiry boundary: a challenge must start strictly before expiry.
An open (PENDING) round that crosses expiry resolves by round
rules -- settle/appeal take precedence, expire() only works with
no open round. A final ALLOW that lands after expiry returns to
LIVE only so expire() can immediately refund B; no new challenge
can start at or after expiry.

Pool: verify-time CLAIM_FALSE forfeits B to a permanent protocol
reserve. The pool has NO beneficiary and NO withdrawal path -- it
is a trustless sink (burned-to-pool), reported in get_stats /
get_pool_stats. Nobody, including the deployer, can recover it.

All payouts are pull-payment credits; withdraw() zeroes the credit
before transfer. Conservation
  deposited == held_in_positions + pool + credits_outstanding
               + withdrawn
is asserted on every money write, in exact integer wei.
"""
from genlayer import *
import hashlib
import html
import json
import re
import unicodedata
from datetime import datetime, timezone

PROTOCOL = "pagebond-v3.1"
MIN_BOND_WEI = 10 ** 17          # 0.1 GEN
MAX_BOND_WEI = 5 * 10 ** 18      # 5 GEN
APPEAL_WINDOW_SECS = 300
CHALLENGE_COOLDOWN_SECS = 24 * 3600
MAX_SETTLED_ROUNDS = 10
MAX_VERIFY_ATTEMPTS = 3          # inconclusive/policy grace budget
MIN_LIFETIME_SECS = 60
MAX_LIFETIME_SECS = 90 * 24 * 3600
MAX_ID_CHARS = 96
MAX_URL_CHARS = 500
MIN_QUOTE_CHARS = 24
MIN_QUOTE_WORDS = 4
MAX_QUOTE_CHARS = 500
MAX_BODY_BYTES = 262144          # 256 KiB
MAX_EVIDENCE_HISTORY = 20
ACTIVE_STATES = ("OPEN", "LIVE", "PENDING")
TERMINAL_STATES = ("CANCELLED", "ABORTED", "FORFEITED", "EXPIRED", "CLOSED_FALSE")

# Fixed reason_code table. Category is derived from the reason.
#   QUOTE_FOUND        ALLOW       category OK
#   QUOTE_ABSENT       CLAIM_FALSE category CLAIM_FALSE
#   NETWORK_ERROR      FETCH_ERROR category FETCH_ERROR
#   HTTP_STATUS        FETCH_ERROR category FETCH_ERROR
#   REDIRECT           FETCH_ERROR category FETCH_ERROR
#   EMPTY_BODY         FETCH_ERROR category FETCH_ERROR
#   OVERSIZED_BODY     FETCH_ERROR category FETCH_ERROR
#   INVALID_UTF8       FETCH_ERROR category FETCH_ERROR
REASON_OK = "QUOTE_FOUND"
REASON_CLAIM_FALSE = "QUOTE_ABSENT"
POLICY_REASONS = ()  # probe: no final_url, redirects invisible
FETCH_REASONS = (
    "NETWORK_ERROR", "HTTP_STATUS", "REDIRECT", "EMPTY_BODY",
    "OVERSIZED_BODY", "INVALID_UTF8",
)
POOL_BENEFICIARY = ("none: permanent protocol reserve "
                    "(burned-to-pool), no owner withdrawal")


def _now() -> int:
    raw = None
    try:
        raw = gl.message_raw.get("datetime")
    except Exception:
        raw = None
    if not raw:
        # Fail closed: never fall back to a local clock, which would
        # differ across validators and move money on divergent time.
        raise gl.vm.UserError("missing block datetime")
    text = str(raw).strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except Exception:
        raise gl.vm.UserError("invalid block datetime")
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return int(parsed.timestamp())


def _sender() -> str:
    return gl.message.sender_address.as_hex.lower()


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise gl.vm.UserError(message)


def _check_id(value: str) -> str:
    text = str(value).strip()
    _require(0 < len(text) <= MAX_ID_CHARS, "invalid position id")
    _require(all(c.isalnum() or c in "-_" for c in text),
             "position id must be alphanumeric, dash or underscore")
    return text


_UNRESERVED = ("ABCDEFGHIJKLMNOPQRSTUVWXYZ"
               "abcdefghijklmnopqrstuvwxyz0123456789-._~")


def _pct_normalize(text: str) -> str:
    """Percent-decode unreserved chars; uppercase remaining escapes.

    Rejects invalid escapes, controls, spaces, backslashes and raw
    non-ASCII (URLs must arrive percent-encoded / punycode), so two
    spellings of one URL cannot mint two canonical keys.
    """
    out = []
    i = 0
    while i < len(text):
        c = text[i]
        if c == "%":
            _require(i + 2 < len(text), "invalid percent escape")
            hexpair = text[i + 1:i + 3]
            _require(all(h in "0123456789abcdefABCDEF" for h in hexpair),
                     "invalid percent escape")
            decoded = chr(int(hexpair, 16))
            if decoded in _UNRESERVED:
                out.append(decoded)
            else:
                out.append("%" + hexpair.upper())
            i += 3
        else:
            _require(33 <= ord(c) <= 126 and c not in '\\"<>^`{|}',
                     "invalid url character")
            out.append(c)
            i += 1
    return "".join(out)


def _canonical_url(value: str) -> str:
    """Validate https-only and canonicalize for the uniqueness key.

    Rules: scheme/host lowercased; default port :443 stripped
    (leading zeros normalized); fragment stripped; percent-decode
    unreserved + uppercase other escapes; dot segments resolved;
    trailing slash stripped (root keeps "/"); query pairs kept,
    duplicates preserved, sorted by (key, value). Host must be a
    public ASCII domain: credentials, IP literals (incl. bracketed
    and all-numeric forms), localhost, .local/.internal, dotless
    hosts, underscores and raw IDN (non-ASCII) are rejected --
    IDN owners must submit the punycode (xn--) form. Validators
    fetch this URL, so it must never point inside infrastructure.
    """
    text = str(value).strip()
    _require(0 < len(text) <= MAX_URL_CHARS, "url required with size bounds")
    _require(text.lower().startswith("https://"), "url must be https")
    rest = text[8:].split("#", 1)[0]          # fragment never canonical
    authority, _, tail = rest.partition("/")
    _require("@" not in authority, "url credentials not allowed")
    _require("[" not in authority and "]" not in authority
             and "%" not in authority and "_" not in authority,
             "invalid url host")
    host, colon, port = authority.lower().partition(":")
    _require(":" not in port, "invalid url authority")
    _require(all(ord(c) < 128 for c in host),
             "idn host must be punycode")
    _require(bool(host) and "." in host and len(host) <= 253,
             "url host must be a public domain")
    _require(host != "localhost" and not host.endswith(".local")
             and not host.endswith(".internal"), "url host not public")
    labels = host.split(".")
    for label in labels:
        _require(0 < len(label) <= 63, "invalid url host label")
        _require(all(c.isalnum() or c == "-" for c in label),
                 "invalid url host")
        _require(not label.startswith("-") and not label.endswith("-"),
                 "invalid url host label")
    _require(not all(label.isdigit() for label in labels),
             "ip literal hosts not allowed")
    _require(not labels[-1].isdigit()
             and not labels[-1].startswith("0x"),
             "ip literal hosts not allowed")
    hostport = host
    if colon:
        _require(port.isdigit() and 1 <= int(port) <= 65535,
                 "invalid url port")
        if int(port) != 443:
            hostport = host + ":" + str(int(port))
    path_query = "/" + tail if tail else "/"
    path, qmark, query = path_query.partition("?")
    path = _pct_normalize(path)
    # Resolve dot segments (after %2e decoding) so /a/../b == /b.
    segments = []
    for seg in path.split("/"):
        if seg in ("", "."):
            continue
        if seg == "..":
            if segments:
                segments.pop()
            continue
        segments.append(seg)
    path = "/" + "/".join(segments)
    if qmark and query:
        pairs = []
        for pair in query.split("&"):
            _require(pair != "", "invalid url query")
            key, eq, val = pair.partition("=")
            pairs.append((_pct_normalize(key), _pct_normalize(val), bool(eq)))
        pairs.sort(key=lambda p: (p[0], p[1]))
        rendered = "&".join(k + ("=" + v if eq else "")
                            for k, v, eq in pairs)
        return "https://" + hostport + path + "?" + rendered
    return "https://" + hostport + path


def _host_of(url: str) -> str:
    return url.split("/")[2].split(":")[0].lower()


def _collapse(text: str) -> str:
    """Exact normalization for quote and visible body text alike:
    HTML entities decoded, zero-width chars removed, unicode NFC,
    every whitespace run collapsed to one space, ends trimmed.
    Case is preserved: verbatim means verbatim."""
    decoded = html.unescape(str(text))
    decoded = decoded.replace("\u200b", "").replace("\ufeff", "")
    nfc = unicodedata.normalize("NFC", decoded)
    return " ".join(nfc.split())


def normalize_text(text: str) -> str:
    """Quote normalization (quote is plain text, not HTML)."""
    return _collapse(text)


_HIDDEN_BLOCK = re.compile(
    r"<(script|style|head|title|noscript|template)\b[^>]*>.*?</\1\s*>",
    re.IGNORECASE | re.DOTALL)
_HIDDEN_ATTR = re.compile(
    r"<([a-zA-Z][a-zA-Z0-9]*)\b[^>]*"
    r"(?:\bhidden\b|display\s*:\s*none|visibility\s*:\s*hidden)"
    r"[^>]*>.*?</\1\s*>",
    re.IGNORECASE | re.DOTALL)


def visible_text(body: str) -> str:
    """Visible text only: comments, script/style/head/title/
    noscript/template blocks and hidden/display:none elements are
    stripped before tag removal, so a quote stuffed into metadata,
    a comment or a script can never produce ALLOW. Regex-based
    extraction is an approximation (nested same-tag hidden blocks,
    malformed HTML) -- documented in SECURITY.md."""
    text = re.sub(r"<!--.*?-->", " ", str(body), flags=re.DOTALL)
    text = _HIDDEN_BLOCK.sub(" ", text)
    previous = None
    while previous != text:            # peel nested hidden wrappers
        previous = text
        text = _HIDDEN_ATTR.sub(" ", text)
    text = re.sub(r"<[^>]*>", " ", text)
    return _collapse(text)


def _check_quote(value: str) -> str:
    text = str(value)
    _require(len(text) <= MAX_QUOTE_CHARS, "quote too long")
    normalized = normalize_text(text)
    _require(len(normalized) >= MIN_QUOTE_CHARS,
             "quote needs at least 24 normalized chars")
    _require(len(normalized.split()) >= MIN_QUOTE_WORDS,
             "quote needs at least 4 words")
    return normalized


def _category(reason_code: str) -> str:
    if reason_code == REASON_OK:
        return "OK"
    if reason_code == REASON_CLAIM_FALSE:
        return "CLAIM_FALSE"
    return "FETCH_ERROR"


def _outcome(reason_code: str) -> str:
    category = _category(reason_code)
    if category == "OK":
        return "ALLOW"
    if category == "FETCH_ERROR":
        return "FETCH_ERROR"
    return "CLAIM_FALSE"


def _status_category(status) -> str:
    if status is None:
        return "unknown"
    if status == 0:
        return "network"
    return str(status // 100) + "xx"


def _verdict(reason_code: str, body_sha256: str = "",
             requested_url: str = "", status=None,
             visible_text_sha256: str = "") -> dict:
    return {
        "verdict": _outcome(reason_code),
        "reason_code": reason_code,
        "category": _category(reason_code),
        "body_sha256": body_sha256,
        "visible_text_sha256": visible_text_sha256,
        "requested_url": requested_url[:500],
        "status_code": int(status) if status is not None else 0,
        "status_category": _status_category(status),
    }


def _fetch_verdict(url: str, normalized_quote: str) -> dict:
    """Runs inside the nondet block. Deterministic; FETCH_ERROR is
    inconclusive, only CLAIM_FALSE (incl. policy) can slash."""
    try:
        response = gl.nondet.web.get(url)
    except Exception:
        return _verdict("NETWORK_ERROR", "", url)
    status = getattr(response, "status", None)
    if status is None:
        status = getattr(response, "status_code", None)
    if status is not None:
        try:
            status = int(status)
        except Exception:
            return _verdict("HTTP_STATUS", "", url)
    final_text = url  # requested URL; runtime hides redirect target
    body = getattr(response, "body", None)
    digest = ""
    visible_digest = ""
    if isinstance(body, (bytes, bytearray)) and body:
        digest = hashlib.sha256(bytes(body)).hexdigest()
    elif isinstance(body, str) and body:
        digest = hashlib.sha256(body.encode("utf-8")).hexdigest()
    # Normalized visible-text hash for every outcome where the body
    # is decodable and within cap. This (not the raw body hash) is
    # consensus-critical: comments/whitespace/markup churn that does
    # not change visible text must not split validators (P0-04).
    try:
        raw0 = body.encode("utf-8") if isinstance(body, str) else bytes(body or b"")
        if len(raw0) <= MAX_BODY_BYTES:
            visible_digest = hashlib.sha256(
                visible_text(raw0.decode("utf-8")).encode("utf-8")).hexdigest()
    except Exception:
        visible_digest = ""
    if status is not None:
        if 300 <= status < 400:
            return _verdict("REDIRECT", digest, final_text, status, visible_digest)
        if status != 200:
            return _verdict("HTTP_STATUS", digest, final_text, status, visible_digest)
    if body is None:
        return _verdict("EMPTY_BODY", "", final_text, status, visible_digest)
    if isinstance(body, str):
        raw = body.encode("utf-8")
        text = body
    else:
        raw = bytes(body)
        if len(raw) > MAX_BODY_BYTES:
            return _verdict("OVERSIZED_BODY", digest, final_text, status, visible_digest)
        try:
            text = raw.decode("utf-8")  # strict: invalid UTF-8 fails
        except Exception:
            return _verdict("INVALID_UTF8", digest, final_text, status, visible_digest)
    if len(raw) > MAX_BODY_BYTES:
        return _verdict("OVERSIZED_BODY", digest, final_text, status, visible_digest)
    if not text.strip():
        return _verdict("EMPTY_BODY", digest, final_text, status, visible_digest)
    if normalized_quote in visible_text(text):
        return _verdict(REASON_OK, digest, final_text, status, visible_digest)
    return _verdict(REASON_CLAIM_FALSE, digest, final_text, status, visible_digest)


def _validate_candidate(data, url: str) -> dict:
    _require(isinstance(data, dict), "verdict candidate is not an object")
    reason = data.get("reason_code")
    _require(reason == REASON_OK or reason == REASON_CLAIM_FALSE
             or reason in POLICY_REASONS or reason in FETCH_REASONS,
             "invalid reason_code")
    rebuilt = _verdict(reason, str(data.get("body_sha256", "")),
                       str(data.get("requested_url", "")),
                       data.get("status_code") or None,
                       str(data.get("visible_text_sha256", "")))
    _require(data.get("verdict") == rebuilt["verdict"],
             "verdict and reason_code disagree")
    _require(data.get("category") == rebuilt["category"],
             "verdict category mismatch")
    _require(data.get("status_category") == rebuilt["status_category"],
             "status category mismatch")
    _require(rebuilt["requested_url"] == url,
             "evidence must name the requested URL")
    if rebuilt["verdict"] in ("ALLOW", "CLAIM_FALSE") \
            and reason == REASON_CLAIM_FALSE:
        _require(bool(rebuilt["body_sha256"]),
                 "claim-false verdict needs body hash")
    return rebuilt


@gl.evm.contract_interface
class _Payee:
    class View:
        pass

    class Write:
        pass


def _send_gen(recipient: Address, amount: int) -> None:
    if amount <= 0:
        return
    _Payee(recipient).emit_transfer(value=u256(amount))


class PageBond(gl.Contract):
    positions: TreeMap[str, str]
    credits: TreeMap[str, str]
    active_index: TreeMap[str, str]
    meta: TreeMap[str, str]
    total_deposited_wei: u256
    total_held_wei: u256
    pool_wei: u256
    total_credits_wei: u256
    total_withdrawn_wei: u256
    positions_created: u256
    pool_forfeitures: u256
    total_settled_rounds: u256
    total_void_rounds: u256
    total_challenges: u256

    def __init__(self):
        self.total_deposited_wei = u256(0)
        self.total_held_wei = u256(0)
        self.pool_wei = u256(0)
        self.total_credits_wei = u256(0)
        self.total_withdrawn_wei = u256(0)
        self.positions_created = u256(0)
        self.pool_forfeitures = u256(0)
        self.total_settled_rounds = u256(0)
        self.total_void_rounds = u256(0)
        self.total_challenges = u256(0)

    # -- accounting ------------------------------------------------------
    def _assert_conservation(self) -> None:
        deposited = int(self.total_deposited_wei)
        accounted = (int(self.total_held_wei) + int(self.pool_wei)
                     + int(self.total_credits_wei)
                     + int(self.total_withdrawn_wei))
        _require(deposited == accounted, "money conservation violated")

    def _credit(self, address: str, amount: int) -> None:
        if amount <= 0:
            return
        current = int(self.credits.get(address, "0"))
        self.credits[address] = str(current + amount)
        self.total_credits_wei = u256(int(self.total_credits_wei) + amount)

    def _position(self, position_id: str) -> dict:
        raw = self.positions.get(position_id, "")
        _require(bool(raw), "unknown position")
        return json.loads(raw)

    def _save(self, pos: dict) -> None:
        held = int(pos["held_wei"])
        _require(held >= 0, "position held underflow")
        if pos["state"] in TERMINAL_STATES:
            _require(held == 0, "terminal position still holds funds")
        self.positions[pos["position_id"]] = json.dumps(pos, sort_keys=True)
        self._assert_conservation()

    def _clear_active(self, pos: dict) -> None:
        key = pos["active_key"]
        if self.active_index.get(key, "") == pos["position_id"]:
            self.active_index[key] = ""

    def _judge(self, pos: dict, now: int, phase: str) -> dict:
        """Consensus fetch. Validators must agree on outcome AND
        category, because category decides whether money can move
        at all (FETCH_ERROR) or which way it moves (CLAIM_FALSE /
        ALLOW). Records fetch evidence on the
        position: timestamp, status category/code, requested URL,
        body hash, quote hash, reason_code."""
        url = pos["url"]
        quote = pos["quote"]

        def leader_fn():
            return _fetch_verdict(url, quote)

        def validator_fn(candidate):
            if not isinstance(candidate, gl.vm.Return):
                return False
            try:
                proposed = _validate_candidate(candidate.calldata, url)
                mine = _fetch_verdict(url, quote)
                # Consensus-critical (P0-04): verdict/category,
                # reason, HTTP status and normalized visible-text
                # SHA-256, for ALL outcomes. The raw body_sha256 is
                # recorded as evidence only and is NOT compared, so
                # comment/whitespace/markup-only churn is accepted.
                return (mine["verdict"] == proposed["verdict"]
                        and mine["category"] == proposed["category"]
                        and mine["reason_code"] == proposed["reason_code"]
                        and mine["status_code"] == proposed["status_code"]
                        and mine["visible_text_sha256"]
                        == proposed["visible_text_sha256"])
            except Exception:
                return False

        result = _validate_candidate(
            gl.vm.run_nondet_unsafe(leader_fn, validator_fn), url)
        evidence = dict(result)
        evidence["phase"] = phase
        evidence["fetched_at"] = now
        evidence["quote_sha256"] = pos["quote_sha256"]
        pos["last_verdict"] = result["verdict"]
        pos["last_reason"] = result["reason_code"]
        pos["last_category"] = result["category"]
        pos["last_fetch_at"] = now
        pos["last_status_category"] = result["status_category"]
        pos["last_requested_url"] = result["requested_url"]
        pos["last_body_sha256"] = result["body_sha256"]
        pos["last_visible_text_sha256"] = result["visible_text_sha256"]
        history = pos.get("evidence_history", [])
        history.append(evidence)
        pos["evidence_history"] = history[-MAX_EVIDENCE_HISTORY:]
        return result

    # -- create / cancel / verify -----------------------------------------
    @gl.public.write.payable
    def create(self, position_id: str, url: str, quote: str,
               lifetime_secs: u256) -> None:
        position_id = _check_id(position_id)
        _require(position_id not in self.positions, "position id exists")
        bond = int(gl.message.value)
        _require(MIN_BOND_WEI <= bond <= MAX_BOND_WEI,
                 "bond must be 0.1 to 5 GEN")
        lifetime = int(lifetime_secs)
        _require(MIN_LIFETIME_SECS <= lifetime <= MAX_LIFETIME_SECS,
                 "lifetime out of range")
        canonical = _canonical_url(url)
        normalized_quote = _check_quote(quote)
        owner = _sender()
        active_key = hashlib.sha256(
            (owner + "|" + canonical).encode("utf-8")).hexdigest()
        _require(not self.active_index.get(active_key, ""),
                 "one active position per owner and canonical url")
        now = _now()
        pos = {
            "position_id": position_id, "owner": owner,
            "url": canonical, "quote": normalized_quote,
            "quote_sha256": hashlib.sha256(
                normalized_quote.encode("utf-8")).hexdigest(),
            "bond_wei": bond, "held_wei": bond, "state": "OPEN",
            "created_at": now, "expires_at": now + lifetime,
            "active_key": active_key, "round": 0,
            "settled_rounds": 0, "void_rounds": 0, "total_challenges": 0,
            "verify_attempts": 0, "cooldown_until": 0,
            "challenger": "", "challenge_wei": 0, "appeal_wei": 0,
            "appeal_by": "", "provisional_verdict": "",
            "provisional_reason": "", "provisional_category": "",
            "final_verdict": "", "final_reason": "",
            "final_category": "", "last_verdict": "",
            "last_reason": "", "last_category": "",
            "last_fetch_at": 0, "last_status_category": "",
            "last_requested_url": "", "last_body_sha256": "",
            "last_visible_text_sha256": "",
            "evidence_history": [], "challenge_at": 0,
            "appeal_deadline_at": 0, "closed_at": 0,
        }
        self.active_index[active_key] = position_id
        ids = json.loads(self.meta.get("position_ids", "[]"))
        ids.append(position_id)
        self.meta["position_ids"] = json.dumps(ids)
        self.total_deposited_wei = u256(int(self.total_deposited_wei) + bond)
        self.total_held_wei = u256(int(self.total_held_wei) + bond)
        self.positions_created = u256(int(self.positions_created) + 1)
        self._save(pos)

    @gl.public.write
    def cancel(self, position_id: str) -> None:
        pos = self._position(_check_id(position_id))
        _require(_sender() == pos["owner"], "only owner may cancel")
        _require(pos["state"] == "OPEN", "cancel only before LIVE")
        bond = int(pos["bond_wei"])
        _require(int(pos["held_wei"]) == bond, "held mismatch on cancel")
        pos["held_wei"] = 0
        pos["state"] = "CANCELLED"
        pos["closed_at"] = _now()
        self.total_held_wei = u256(int(self.total_held_wei) - bond)
        self._credit(pos["owner"], bond)
        self._clear_active(pos)
        self._save(pos)

    @gl.public.write
    def verify(self, position_id: str) -> None:
        """OPEN -> LIVE on ALLOW. QUOTE_ABSENT forfeits B to the
        pool at once. FETCH_ERROR has a grace budget of
        MAX_VERIFY_ATTEMPTS attempts: the position stays OPEN
        (owner may retry or cancel-refund); on the final attempt
        FETCH_ERROR cancels with a full refund."""
        pos = self._position(_check_id(position_id))
        _require(_sender() == pos["owner"], "only owner may verify")
        _require(pos["state"] == "OPEN", "verify only from OPEN")
        now = _now()
        _require(now < int(pos["expires_at"]), "position already expired")
        result = self._judge(pos, now, "verify")
        pos["verify_attempts"] = int(pos["verify_attempts"]) + 1
        bond = int(pos["bond_wei"])
        if result["verdict"] == "ALLOW":
            pos["state"] = "LIVE"
            pos["final_verdict"] = "ALLOW"
            pos["final_reason"] = result["reason_code"]
            pos["final_category"] = result["category"]
        elif result["reason_code"] == REASON_CLAIM_FALSE:
            pos["held_wei"] = 0
            pos["state"] = "FORFEITED"
            pos["closed_at"] = now
            pos["final_verdict"] = "CLAIM_FALSE"
            pos["final_reason"] = result["reason_code"]
            pos["final_category"] = result["category"]
            self.total_held_wei = u256(int(self.total_held_wei) - bond)
            self.pool_wei = u256(int(self.pool_wei) + bond)
            self.pool_forfeitures = u256(int(self.pool_forfeitures) + 1)
            self._clear_active(pos)
        elif int(pos["verify_attempts"]) >= MAX_VERIFY_ATTEMPTS:
            # FETCH_ERROR budget exhausted: inconclusive, refund.
            pos["held_wei"] = 0
            pos["state"] = "ABORTED"
            pos["closed_at"] = now
            pos["final_verdict"] = "FETCH_ERROR"
            pos["final_reason"] = result["reason_code"]
            pos["final_category"] = result["category"]
            self.total_held_wei = u256(int(self.total_held_wei) - bond)
            self._credit(pos["owner"], bond)
            self._clear_active(pos)
        # else: inconclusive/policy within grace -- stays OPEN.
        self._save(pos)

    # -- challenge / appeal / settle ---------------------------------------
    @gl.public.write.payable
    def challenge(self, position_id: str) -> None:
        pos = self._position(_check_id(position_id))
        challenger = _sender()
        _require(challenger != pos["owner"], "self-challenge rejected")
        _require(pos["state"] == "LIVE", "challenge only a LIVE position")
        now = _now()
        _require(now < int(pos["expires_at"]),
                 "challenge must start before expiry")
        _require(now >= int(pos["cooldown_until"]),
                 "challenge cooldown after last round")
        _require(int(pos["settled_rounds"]) < MAX_SETTLED_ROUNDS,
                 "max settled rounds reached")
        stake = int(gl.message.value)
        _require(stake == int(pos["bond_wei"]),
                 "challenge bond must equal bond exactly (C == B)")
        result = self._judge(pos, now, "challenge")
        pos["round"] = int(pos["round"]) + 1
        # Every valid challenge counts here, including FETCH_ERROR
        # void rounds; only settled rounds consume the cap (P0-02).
        pos["total_challenges"] = int(pos.get("total_challenges", 0)) + 1
        self.total_challenges = u256(int(self.total_challenges) + 1)
        self.total_deposited_wei = u256(int(self.total_deposited_wei) + stake)
        if result["verdict"] == "FETCH_ERROR":
            # Void round: nobody wins, C refunded via credit, B
            # stays locked, cooldown starts. No appeal exists.
            pos["void_rounds"] = int(pos["void_rounds"]) + 1
            pos["cooldown_until"] = now + CHALLENGE_COOLDOWN_SECS
            self.total_void_rounds = u256(int(self.total_void_rounds) + 1)
            self._credit(challenger, stake)
            self._save(pos)
            return
        pos["challenger"] = challenger
        pos["challenge_wei"] = stake
        pos["appeal_wei"] = 0
        pos["appeal_by"] = ""
        pos["provisional_verdict"] = result["verdict"]
        pos["provisional_reason"] = result["reason_code"]
        pos["provisional_category"] = result["category"]
        pos["challenge_at"] = now
        pos["appeal_deadline_at"] = now + APPEAL_WINDOW_SECS
        pos["held_wei"] = int(pos["held_wei"]) + stake
        pos["state"] = "PENDING"
        self.total_held_wei = u256(int(self.total_held_wei) + stake)
        self._save(pos)

    def _clear_round(self, pos: dict) -> None:
        pos["challenger"] = ""
        pos["challenge_wei"] = 0
        pos["appeal_wei"] = 0
        pos["appeal_by"] = ""
        pos["provisional_verdict"] = ""
        pos["provisional_reason"] = ""
        pos["provisional_category"] = ""
        pos["challenge_at"] = 0
        pos["appeal_deadline_at"] = 0

    def _settle_final(self, pos: dict, verdict: str, reason: str,
                      category: str, now: int) -> None:
        bond = int(pos["bond_wei"])
        stake = int(pos["challenge_wei"])
        appeal = int(pos["appeal_wei"])
        _require(verdict in ("ALLOW", "CLAIM_FALSE"),
                 "only ALLOW or CLAIM_FALSE can settle")
        _require(int(pos["held_wei"]) == bond + stake + appeal,
                 "held mismatch at settlement")
        pos["final_verdict"] = verdict
        pos["final_reason"] = reason
        pos["final_category"] = category
        pos["settled_rounds"] = int(pos["settled_rounds"]) + 1
        pos["cooldown_until"] = now + CHALLENGE_COOLDOWN_SECS
        self.total_settled_rounds = u256(int(self.total_settled_rounds) + 1)
        if verdict == "ALLOW":
            # Owner wins: credited C + A, B stays locked (expire()
            # refunds B if expiry already passed during the round).
            pos["held_wei"] = bond
            pos["state"] = "LIVE"
            self.total_held_wei = u256(
                int(self.total_held_wei) - stake - appeal)
            self._credit(pos["owner"], stake + appeal)
        else:
            # Challenger wins: credited B + C + A, position closes.
            pos["held_wei"] = 0
            pos["state"] = "CLOSED_FALSE"
            pos["closed_at"] = now
            self.total_held_wei = u256(
                int(self.total_held_wei) - bond - stake - appeal)
            self._credit(pos["challenger"], bond + stake + appeal)
            self._clear_active(pos)
        self._clear_round(pos)
        self._save(pos)

    @gl.public.write.payable
    def appeal(self, position_id: str) -> None:
        pos = self._position(_check_id(position_id))
        _require(pos["state"] == "PENDING", "appeal only while PENDING")
        now = _now()
        _require(now <= int(pos["appeal_deadline_at"]),
                 "appeal window closed")
        _require(not pos["appeal_by"], "one appeal per challenge round")
        appellant = _sender()
        provisional = pos["provisional_verdict"]
        loser = pos["challenger"] if provisional == "ALLOW" else pos["owner"]
        _require(appellant == loser, "only the loser of V1 may appeal")
        required = int(pos["bond_wei"]) + int(pos["challenge_wei"])
        paid = int(gl.message.value)
        _require(paid == required,
                 "appeal bond must equal B + C for either appellant")
        # Fresh fetch in this transaction, after the challenge fetch.
        # The appeal window is the grace period for a policy
        # provisional: only a second CLAIM_FALSE makes it final.
        result = self._judge(pos, now, "appeal")
        pos["appeal_wei"] = paid
        pos["appeal_by"] = appellant
        pos["held_wei"] = int(pos["held_wei"]) + paid
        self.total_deposited_wei = u256(int(self.total_deposited_wei) + paid)
        self.total_held_wei = u256(int(self.total_held_wei) + paid)
        if result["verdict"] == "FETCH_ERROR":
            # P0-01: inconclusive appeal refunds ONLY the appeal
            # stake A to the appellant and settles the first
            # verdict V1 exactly as if no appeal had been filed.
            # V1 CLAIM_FALSE: challenger gets B+C, owner keeps A
            # refund. V1 ALLOW: owner gets C, B stays locked,
            # challenger keeps A refund. The round counts as
            # settled (cap + cooldown), never as void.
            v1_verdict = pos["provisional_verdict"]
            v1_reason = pos["provisional_reason"]
            v1_category = pos["provisional_category"]
            pos["appeal_wei"] = 0
            pos["held_wei"] = int(pos["held_wei"]) - paid
            self.total_held_wei = u256(int(self.total_held_wei) - paid)
            self._credit(appellant, paid)
            self._settle_final(pos, v1_verdict, v1_reason,
                               v1_category, now)
            return
        self._settle_final(pos, result["verdict"], result["reason_code"],
                           result["category"], now)

    @gl.public.write
    def settle(self, position_id: str) -> None:
        pos = self._position(_check_id(position_id))
        _require(pos["state"] == "PENDING", "settle only while PENDING")
        now = _now()
        _require(now > int(pos["appeal_deadline_at"]),
                 "appeal window still open")
        _require(not pos["appeal_by"], "appeal already settled this round")
        # Settle takes precedence over expire: a PENDING round that
        # crossed expiry still resolves by round rules here.
        self._settle_final(pos, pos["provisional_verdict"],
                           pos["provisional_reason"],
                           pos["provisional_category"], now)

    # -- expire / withdraw ---------------------------------------------------
    @gl.public.write
    def expire(self, position_id: str) -> None:
        pos = self._position(_check_id(position_id))
        _require(pos["state"] in ("OPEN", "LIVE"),
                 "expire only with no open round (settle first)")
        now = _now()
        _require(now >= int(pos["expires_at"]), "not yet expired")
        bond = int(pos["bond_wei"])
        _require(int(pos["held_wei"]) == bond, "held mismatch on expire")
        pos["held_wei"] = 0
        pos["state"] = "EXPIRED"
        pos["closed_at"] = now
        self.total_held_wei = u256(int(self.total_held_wei) - bond)
        self._credit(pos["owner"], bond)
        self._clear_active(pos)
        self._save(pos)

    @gl.public.write
    def withdraw(self) -> None:
        who = _sender()
        amount = int(self.credits.get(who, "0"))
        _require(amount > 0, "no credit to withdraw")
        # No fetch / nondet work in withdraw (P0-05). Zero the
        # credit BEFORE the async transfer so a re-entrant call
        # sees an empty credit; if the transfer reverts, restore
        # the credit in full and re-raise (on-chain the revert is
        # atomic, this keeps local/stub state equally safe).
        self.credits[who] = "0"
        self.total_credits_wei = u256(int(self.total_credits_wei) - amount)
        self.total_withdrawn_wei = u256(int(self.total_withdrawn_wei) + amount)
        self._assert_conservation()
        try:
            _send_gen(Address(who), amount)
        except Exception:
            self.credits[who] = str(amount)
            self.total_credits_wei = u256(
                int(self.total_credits_wei) + amount)
            self.total_withdrawn_wei = u256(
                int(self.total_withdrawn_wei) - amount)
            self._assert_conservation()
            raise

    # -- views -----------------------------------------------------------------
    @gl.public.view
    def get_protocol_version(self) -> str:
        return PROTOCOL

    @gl.public.view
    def get_position(self, position_id: str) -> str:
        raw = self.positions.get(str(position_id).strip(), "")
        return raw

    @gl.public.view
    def get_positions(self, offset: u256, limit: u256) -> str:
        ids = json.loads(self.meta.get("position_ids", "[]"))
        start = int(offset)
        count = min(int(limit), 50)
        page = ids[start:start + count] if start < len(ids) else []
        return json.dumps(
            [json.loads(self.positions[i]) for i in page], sort_keys=True)

    @gl.public.view
    def get_credit(self, address: str) -> str:
        return self.credits.get(str(address).strip().lower(), "0")

    @gl.public.view
    def get_pool_stats(self) -> str:
        return json.dumps({
            "pool_wei": int(self.pool_wei),
            "pool_forfeitures": int(self.pool_forfeitures),
            "pool_beneficiary": POOL_BENEFICIARY,
            "pool_withdrawable": False,
        }, sort_keys=True)

    @gl.public.view
    def get_stats(self) -> str:
        deposited = int(self.total_deposited_wei)
        accounted = (int(self.total_held_wei) + int(self.pool_wei)
                     + int(self.total_credits_wei)
                     + int(self.total_withdrawn_wei))
        return json.dumps({
            "protocol": PROTOCOL,
            "positions_created": int(self.positions_created),
            "total_deposited_wei": deposited,
            "total_held_wei": int(self.total_held_wei),
            "pool_wei": int(self.pool_wei),
            "pool_forfeitures": int(self.pool_forfeitures),
            "pool_beneficiary": POOL_BENEFICIARY,
            "total_credits_wei": int(self.total_credits_wei),
            "total_withdrawn_wei": int(self.total_withdrawn_wei),
            "total_settled_rounds": int(self.total_settled_rounds),
            "total_void_rounds": int(self.total_void_rounds),
            "total_challenges": int(self.total_challenges),
            "challenge_rule": "C == B exactly",
            "appeal_rule": "A == B + C for either appellant",
            "challenge_cooldown_secs": CHALLENGE_COOLDOWN_SECS,
            "max_settled_rounds": MAX_SETTLED_ROUNDS,
            "max_verify_attempts": MAX_VERIFY_ATTEMPTS,
            "conserved": deposited == accounted,
        }, sort_keys=True)
