#!/usr/bin/env python3
"""Verify deployed PAGEBOND source == local contracts/PageBond.py.
Reads deploy tx contract_code (base64) from Studionet, compares SHA-256.
Deploy script sent code.strip(), so compare against stripped local source.
Read-only: no wallet, no signing, no transaction."""
import base64, hashlib, json, os
from genlayer_py import create_client
from genlayer_py.chains import studionet

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ADDR = "0x9dB4fc9f80159fAF5D7eaba0042457eAD617AE73"
DEPLOY_TX = "0x7aa4460a36a7d0277bc5c07eabd80e6e84b705eecb9a6005fb871a701f7bcf9c"

client = create_client(chain=studionet)
tx = client.get_transaction(DEPLOY_TX)
onchain = base64.b64decode(tx["data"]["contract_code"])
local_raw = open(os.path.join(BASE, "contracts", "PageBond.py"), "rb").read()
local_stripped = local_raw.strip()
result = {
    "contract": ADDR, "deploy_tx": DEPLOY_TX, "chain": "studionet",
    "to_address_matches": (tx.get("to_address") or "").lower() == ADDR.lower(),
    "onchain_source_bytes": len(onchain),
    "onchain_source_sha256": hashlib.sha256(onchain).hexdigest(),
    "local_file_bytes": len(local_raw),
    "local_file_sha256": hashlib.sha256(local_raw).hexdigest(),
    "local_stripped_bytes": len(local_stripped),
    "local_stripped_sha256": hashlib.sha256(local_stripped).hexdigest(),
    "match": onchain == local_stripped,
    "note": "Deploy sent source.strip() (scripts/deploy_demo.py); only difference vs local file is trailing newline. get_code() returns empty for GenVM contracts, so deploy-tx contract_code is the authoritative source.",
}
out = os.path.join(BASE, "docs", "source-verification.json")
json.dump(result, open(out, "w"), indent=2)
print(json.dumps(result, indent=2))
assert result["match"] and result["to_address_matches"]
