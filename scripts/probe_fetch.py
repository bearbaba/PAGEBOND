#!/usr/bin/env python3
"""PAGEBOND fetch-behaviour probe — run BEFORE main deploy.

Why: PageBond._fetch_verdict reads response.status / status_code /
final_url / body from gl.nondet.web.get. Prior contracts in this
workspace only ever read .body, so whether the runtime exposes a
status code, follows redirects silently, truncates oversized
bodies, or raises on network error is UNVERIFIED. Money moves on
these paths, so probe them on testnet with a throwaway contract
first. This script does not deploy or sign anything; it prints the
probe contract and the exact test matrix to execute with Pham's
wallet in GenLayer Studio / genlayer-js.

Probe matrix (each URL fetched once per call, quote chosen so a
200 body would ALLOW):
  1. https://example.com/                  expect ALLOW / QUOTE_FOUND
  2. https://httpbin.org/status/404        expect FETCH_ERROR / HTTP_STATUS
     (if ALLOW or NETWORK_ERROR: status is not exposed as assumed)
  3. https://httpbin.org/redirect-to?url=https://example.com/
     expect FETCH_ERROR / REDIRECT or CLAIM_FALSE / FORBIDDEN_REDIRECT
     (if ALLOW: redirects are followed invisibly -> F1/redirect
      handling must be redesigned before deploy, e.g. compare a
      content hash or require same-host evidence another way)
  4. https://httpbin.org/bytes/300000      expect FETCH_ERROR / OVERSIZED_BODY
     (if body arrives truncated below the cap, record the real cap)
  5. https://nonexistent.invalid/          expect FETCH_ERROR / NETWORK_ERROR
  6. a page with invalid UTF-8 bytes       expect FETCH_ERROR / INVALID_UTF8
     (if the runtime decodes lossily, body arrives as str and this
      reason can never fire — record that)
Record for every call: returned dict, tx hash, finalized status,
and whether leader/validator agreed. Only then deploy PageBond.
"""

PROBE_CONTRACT = '''
# v0.2.16
# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
from genlayer import *
import json

class FetchProbe(gl.Contract):
    last: TreeMap[str, str]

    def __init__(self):
        pass

    @gl.public.write
    def probe(self, url: str) -> None:
        def leader_fn():
            try:
                r = gl.nondet.web.get(url)
            except Exception as e:
                return {"raised": type(e).__name__}
            body = getattr(r, "body", None)
            return {
                "attrs": sorted(a for a in dir(r) if not a.startswith("_")),
                "status": getattr(r, "status", None),
                "status_code": getattr(r, "status_code", None),
                "final_url": str(getattr(r, "final_url", None)),
                "url": str(getattr(r, "url", None)),
                "body_type": type(body).__name__,
                "body_len": len(body) if body is not None else None,
            }

        def validator_fn(candidate):
            return isinstance(candidate, gl.vm.Return)

        result = gl.vm.run_nondet_unsafe(leader_fn, validator_fn)
        self.last[url] = json.dumps(result, sort_keys=True, default=str)

    @gl.public.view
    def get(self, url: str) -> str:
        return self.last.get(url, "")
'''

MATRIX = [
    ("https://example.com/", "ALLOW / QUOTE_FOUND baseline"),
    ("https://httpbin.org/status/404", "FETCH_ERROR / HTTP_STATUS"),
    ("https://httpbin.org/redirect-to?url=https://example.com/",
     "FETCH_ERROR / REDIRECT or CLAIM_FALSE / FORBIDDEN_REDIRECT"),
    ("https://httpbin.org/bytes/300000", "FETCH_ERROR / OVERSIZED_BODY"),
    ("https://nonexistent.invalid/", "FETCH_ERROR / NETWORK_ERROR"),
]

if __name__ == "__main__":
    print(__doc__)
    print("=== probe contract (deploy throwaway, testnet only) ===")
    print(PROBE_CONTRACT)
    print("=== matrix ===")
    for url, expected in MATRIX:
        print(f"probe({url!r})  ->  expect {expected}")
    print("\nNo deployment, signing or wallet creation happens here.")
