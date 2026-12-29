#!/usr/bin/env python3
import json,os,time
from genlayer_py import create_account,create_client
from genlayer_py.chains import studionet
BASE=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ADDR="0x9dB4fc9f80159fAF5D7eaba0042457eAD617AE73"; GEN=10**18; B=GEN//10
def acct(p):
 k=open(os.path.expanduser(p)).read().strip(); return create_account(k if k.startswith("0x") else "0x"+k)
owner=acct("~/.local/share/open-math/muse-agent.key")
chal=acct("~/.local/share/open-math/muse-agent2.key")
co=create_client(chain=studionet,account=owner); cc=create_client(chain=studionet,account=chal)
print("owner",owner.address,"challenger",chal.address,flush=True)
for c,a in [(co,owner),(cc,chal)]:
 if int(c.get_balance(a.address))<GEN: c.fund_account(a.address,GEN); print("faucet",a.address,flush=True)
def fees(c):
 e=c.estimate_transaction_fees(); return {"distribution":e["distribution"],"feeValue":e["feeValue"]}
res={"contract":ADDR,"owner":owner.address,"challenger":chal.address,"steps":[]}
OUT=os.path.join(BASE,"docs","challenge-results.json")
def save(): json.dump(res,open(OUT,"w"),indent=2)
def write(label,c,a,fn,args,value=0):
 tx=c.write_contract(address=ADDR,function_name=fn,account=a,args=args,value=value,fees=fees(c))
 r=c.wait_for_transaction_receipt(tx,wait_until="finalized",retries=300)
 e={"label":label,"tx":tx,"exec":r.get("txExecutionResultName"),"status":r.get("status")}
 res["steps"].append(e); save(); print(label,tx,e["exec"],flush=True); return r
def read(fn,args=[]):
 o=co.read_contract(address=ADDR,function_name=fn,args=args,account=owner); print(fn,o,flush=True); return o
pid="demo-challenge-1"
write("create_challenge_pos",co,owner,"create",[pid,"https://example.com/","This domain is for use in documentation examples without needing permission",86400],B)
write("verify_challenge_pos",co,owner,"verify",[pid]); res["after_verify"]=read("get_position",[pid]); save()
write("challenge",cc,chal,"challenge",[pid],B); res["after_challenge"]=read("get_position",[pid]); save()
write("appeal",cc,chal,"appeal",[pid],2*B); res["after_appeal"]=read("get_position",[pid]); save()
res["owner_credit"]=read("get_credit",[owner.address]); res["challenger_credit"]=read("get_credit",[chal.address]); save()
if int(res["owner_credit"])>0: write("withdraw_owner",co,owner,"withdraw",[])
pid2="demo-claim-false-1"
write("create_false_pos",co,owner,"create",[pid2,"https://example.com/","This sentence is deliberately absent from the example page text",86400],B)
write("verify_claim_false",co,owner,"verify",[pid2]); res["false_position"]=read("get_position",[pid2]); save()
res["stats"]=read("get_stats"); res["pool"]=read("get_pool_stats"); save()
print("done",OUT,flush=True)
