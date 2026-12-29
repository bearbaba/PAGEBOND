#!/usr/bin/env python3
"""Resume PAGEBOND demo after runtime restart; no repeat of landed txs."""
import json, os, time
from genlayer_py import create_account, create_client
from genlayer_py.chains import studionet
BASE=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT=os.path.join(BASE,"docs","demo-results.json")
results=json.load(open(OUT)); addr=results["contract_address"]
key=open(os.path.expanduser("~/.local/share/open-math/muse-agent.key")).read().strip()
if not key.startswith("0x"): key="0x"+key
acct=create_account(key); client=create_client(chain=studionet,account=acct)
def bal(): return int(client.get_balance(acct.address))
def fees():
    e=client.estimate_transaction_fees(); return {"distribution":e["distribution"],"feeValue":e["feeValue"]}
def wait_final(tx):
    for i in range(12):
        try: return client.wait_for_transaction_receipt(tx,wait_until="finalized",retries=300)
        except Exception as e: print(f"wait retry {i+1}: {str(e)[:120]}",flush=True); time.sleep(10)
    raise RuntimeError(tx)
def save():
    results["balance_after_wei"]=bal(); json.dump(results,open(OUT,"w"),indent=2)
def read(fn,args=[]):
    out=client.read_contract(address=addr,function_name=fn,args=args,account=acct)
    print(f"read {fn}: {out}",flush=True); return out
def write(label,fn,args,value=0):
    tx=client.write_contract(address=addr,function_name=fn,account=acct,args=args,value=value,fees=fees())
    r=wait_final(tx)
    e={"label":label,"tx":tx,"status":r.get("status"),"exec":r.get("txExecutionResultName"),"balance_wei":bal()}
    results["steps"].append(e); save(); print(e,flush=True); return r

results["recovery_note"]=("Runtime restart interrupted script after verify_allow; "
 "create_fetch_error position found OPEN on-chain (bond held) but its tx hash was not saved before interruption. "
 "No landed transaction was repeated.")
results["position_allow_after_verify"]=read("get_position",["demo-allow-1"])
results["position_fetch_error_recovered"]=read("get_position",["demo-fetch-error-1"])
save()
write("verify_fetch_error","verify",["demo-fetch-error-1"])
results["position_fetch_error_after_verify"]=read("get_position",["demo-fetch-error-1"]); save()
write("cancel_fetch_error","cancel",["demo-fetch-error-1"])
results["position_fetch_error_after_cancel"]=read("get_position",["demo-fetch-error-1"])
results["credit_before_withdraw_wei"]=read("get_credit",[acct.address]); save()
write("withdraw_fetch_error_refund","withdraw",[])
write("expire_allow","expire",["demo-allow-1"])
results["position_allow_after_expire"]=read("get_position",["demo-allow-1"])
results["credit_before_final_withdraw_wei"]=read("get_credit",[acct.address]); save()
write("withdraw_allow_bond","withdraw",[])
results["stats_final"]=read("get_stats")
results["pool_final"]=read("get_pool_stats")
results["challenge_note"]="Challenge/appeal not run: requires second wallet (self-challenge rejected by contract); no wallet created per instruction."
save(); print(f"saved {OUT} balance_after={results['balance_after_wei']}",flush=True)
