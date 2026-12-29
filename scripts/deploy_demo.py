#!/usr/bin/env python3
"""PAGEBOND v3.1 internal Studionet deploy + lifecycle demo.
Gau testnet wallet only. No real money, no Portal submission."""
import json, os, time
from genlayer_py import create_account, create_client
from genlayer_py.chains import studionet

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KEY_FILE = os.path.expanduser("~/.local/share/open-math/muse-agent.key")
OUT = os.path.join(BASE, "docs", "demo-results.json")
GEN = 10**18
BOND = GEN // 10  # 0.1 GEN

key = open(KEY_FILE).read().strip()
if not key.startswith("0x"): key = "0x" + key
acct = create_account(key)
client = create_client(chain=studionet, account=acct)
print(f"wallet {acct.address}", flush=True)

def bal(): return int(client.get_balance(acct.address))
def fees():
    e = client.estimate_transaction_fees()
    return {"distribution": e["distribution"], "feeValue": e["feeValue"]}
def wait_final(tx):
    for i in range(12):
        try:
            return client.wait_for_transaction_receipt(tx, wait_until="finalized", retries=300)
        except Exception as e:
            print(f"wait retry {i+1} {tx}: {str(e)[:120]}", flush=True); time.sleep(10)
    raise RuntimeError(tx)

results = {"protocol":"pagebond-v3.1","chain":"studionet","wallet":acct.address,
           "internal_only":True,"steps":[],"balance_before_wei":bal()}
print(f"balance_before {results['balance_before_wei']}", flush=True)
if bal() < 2*GEN:
    client.fund_account(acct.address, GEN)
    results["faucet_funded_wei"]=GEN
    print(f"faucet funded, balance {bal()}", flush=True)

def save():
    results["balance_after_wei"]=bal()
    os.makedirs(os.path.dirname(OUT),exist_ok=True)
    json.dump(results, open(OUT,"w"), indent=2)

def step(label, tx):
    r = wait_final(tx)
    entry={"label":label,"tx":tx,"status":r.get("status"),
           "exec":r.get("txExecutionResultName"),"balance_wei":bal()}
    results["steps"].append(entry); save()
    print(f"{label} tx={tx} status={entry['status']} exec={entry['exec']} bal={entry['balance_wei']}",flush=True)
    return r

code = open(os.path.join(BASE,"contracts","PageBond.py")).read().strip()
tx = client.deploy_contract(code=code, account=acct, args=[], fees=fees())
r = step("deploy", tx)
addr = r.get("to_address") or r.get("recipient")
results["contract_address"]=addr; save()
print(f"contract {addr}",flush=True)
assert r.get("txExecutionResultName")=="FINISHED_WITH_RETURN", r.get("consensus_data",{}).get("leader_receipt")
assert addr

def read(fn,args=[]):
    out=client.read_contract(address=addr,function_name=fn,args=args,account=acct)
    print(f"read {fn} {args}: {out}",flush=True); return out
def write(label,fn,args,value=0):
    tx=client.write_contract(address=addr,function_name=fn,account=acct,args=args,value=value,fees=fees())
    return step(label,tx)

results["protocol_version"]=read("get_protocol_version")
# 1) ALLOW lifecycle: create -> verify -> expire -> withdraw
pid="demo-allow-1"
write("create_allow","create",[pid,"https://example.com/",
  "This domain is for use in documentation examples without needing permission",180],BOND)
results["position_allow_after_create"]=read("get_position",[pid])
write("verify_allow","verify",[pid])
results["position_allow_after_verify"]=read("get_position",[pid])
# 2) FETCH_ERROR lifecycle: create -> verify(404) -> cancel -> withdraw later
pid2="demo-fetch-error-1"
write("create_fetch_error","create",[pid2,"https://httpbin.org/status/404",
  "This page intentionally returns a missing resource status",3600],BOND)
write("verify_fetch_error","verify",[pid2])
results["position_fetch_error_after_verify"]=read("get_position",[pid2])
write("cancel_fetch_error","cancel",[pid2])
results["position_fetch_error_after_cancel"]=read("get_position",[pid2])
results["credit_before_withdraw_wei"]=read("get_credit",[acct.address])
write("withdraw_fetch_error_refund","withdraw",[])
# wait expiry of allow position
pos=json.loads(results["position_allow_after_verify"])
wait=max(0,int(pos["expires_at"])-int(time.time())+15)
print(f"waiting {wait}s for expiry",flush=True); time.sleep(wait)
write("expire_allow","expire",[pid])
results["position_allow_after_expire"]=read("get_position",[pid])
results["credit_before_final_withdraw_wei"]=read("get_credit",[acct.address])
write("withdraw_allow_bond","withdraw",[])
results["stats_final"]=read("get_stats")
results["pool_final"]=read("get_pool_stats")
results["challenge_note"]="Challenge/appeal not run: requires second wallet (self-challenge rejected by contract); no wallet created per instruction."
save()
print(f"saved {OUT} balance_after={results['balance_after_wei']}",flush=True)
