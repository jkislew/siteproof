import json
from genlayer_py import create_client, create_account
from genlayer_py.chains import studionet
code=open('contracts/site_proof.py','rb').read()
acct=create_account(); client=create_client(chain=studionet, account=acct)
try:
 client.fund_account(acct.address, 10**19)
except Exception as e: print('fund',e)
tx=client.deploy_contract(code=code, args=[])
print('tx',tx)
r=client.wait_for_transaction_receipt(tx)
print(r)
addr=None
try: addr=r['consensus_data']['leader_receipt'][0]['contract_address']
except Exception:
 try: addr=r.to
 except Exception: pass
print('addr',addr)
json.dump({'hash':str(tx),'address':addr},open('artifacts/deploy.json','w'),indent=2)
# seed project
checks=json.dumps([{"text":"Structural frame completed and documented in progress report","weight_bps":4000},{"text":"Roofing and weatherproofing installed per specification","weight_bps":3000},{"text":"Safety inspection note published with no critical findings","weight_bps":3000}])
h=client.write_contract(address=addr,function_name='register_project',args=['Demo Community Hall  Phase 2',checks,80,55],value=0)
print('seed',h); print(client.wait_for_transaction_receipt(h))
print('counts',client.read_contract(address=addr,function_name='get_counts',args=[]))
print('project',client.read_contract(address=addr,function_name='get_project',args=[1]))
