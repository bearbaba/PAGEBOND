#!/usr/bin/env python3
"""Deploy PAGEBOND fetch probe on Studionet with Gau agent wallet.
Pham approved 28/12/2026. Testnet only, no real money."""
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from probe_fetch import PROBE_CONTRACT, MATRIX

from genlayer_py import create_account, create_client
from genlayer_py.chains import studionet

KEY_FILE = os.path.expanduser("~/.local/share/open-math/muse-agent.key")
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..",
                   "docs", "probe-results.json")
GEN = 10 ** 18


def main():
    key = open(KEY_FILE).read().strip()
    if not key.startswith("0x"):
        key = "0x" + key
    acct = create_account(key)
    client = create_client(chain=studionet, account=acct)
    print(f"Gau wallet {acct.address}", flush=True)
    bal = int(client.get_balance(acct.address))
    print(f"balance {bal} wei", flush=True)
    if bal < GEN // 2:
        client.fund_account(acct.address, GEN)
        bal = int(client.get_balance(acct.address))
        print(f"funded via faucet, balance {bal}", flush=True)

    def fees():
        e = client.estimate_transaction_fees()
        return {"distribution": e["distribution"], "feeValue": e["feeValue"]}

    def wait_final(tx):
        for i in range(12):
            try:
                return client.wait_for_transaction_receipt(
                    tx, wait_until="finalized", retries=300)
            except Exception as e:
                print(f"wait retry {i+1} {tx}: {str(e)[:120]}", flush=True)
                time.sleep(10)
        raise RuntimeError(tx)

    results = {"wallet": acct.address, "chain": "studionet", "calls": []}
    addr = os.environ.get("PROBE_ADDRESS", "").strip()
    if addr:
        print(f"reusing probe {addr}", flush=True)
    else:
        tx = client.deploy_contract(code=PROBE_CONTRACT.strip(), account=acct,
                                    args=[], fees=fees())
        receipt = wait_final(tx)
        addr = receipt.get("to_address") or receipt.get("recipient")
        print(f"deploy tx={tx} addr={addr} "
              f"exec={receipt.get('txExecutionResultName')}", flush=True)
        assert receipt.get("txExecutionResultName") == "FINISHED_WITH_RETURN", \
            receipt.get("consensus_data", {}).get("leader_receipt")
        results["deploy_tx"] = tx
        assert addr, receipt
    results["probe_address"] = addr

    for url, expected in MATRIX:
        tx = client.write_contract(address=addr, function_name="probe",
                                   account=acct, args=[url], fees=fees())
        receipt = wait_final(tx)
        out = client.read_contract(address=addr, function_name="get",
                                   args=[url], account=acct)
        print(f"probe {url}\n  expect {expected}\n  tx={tx} "
              f"status={receipt.get('status')}\n  result={out}", flush=True)
        results["calls"].append({"url": url, "expected": expected,
                                 "tx": tx, "result": out})
        os.makedirs(os.path.dirname(OUT), exist_ok=True)
        json.dump(results, open(OUT, "w"), indent=2)
    print(f"saved {OUT}", flush=True)


if __name__ == "__main__":
    main()
