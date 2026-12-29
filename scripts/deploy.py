import json, time
from genlayer_py import create_client, create_account
from genlayer_py.chains import studionet
code=open('contracts/site_proof.py','rb').read()
acct=create_account(); client=create_client(chain=studionet, account=acct)
try:
 client.fund_account(acct.address, 10**19)
except Exception as e: print('fund',e)
def fees():
 e=client.estimate_transaction_fees(); return {'distribution':e['distribution'],'feeValue':e['feeValue']}
def wait_final(tx):
 time.sleep(90)
 for i in range(12):
  try:
   r=client.wait_for_transaction_receipt(tx)
   print('receipt',tx,r.get('status') if isinstance(r,dict) else r,flush=True); return r
  except Exception as e:
   print('wait retry',i,str(e)[:200],flush=True); time.sleep(30)
 return {}
tx=client.deploy_contract(code=code, account=acct, args=[], fees=fees())
print('tx',tx,flush=True); r=wait_final(tx); addr=None
for path in [('consensus_data','leader_receipt',0,'contract_address'),('data','contract_address'),('contract_address',)]:
 try:
  v=r
  for k in path: v=v[k]
  addr=v; break
 except Exception: pass
print('addr',addr,flush=True)
if not addr:
 print('receipt dump',str(r)[:2000]); raise SystemExit('address not in receipt; check explorer for tx '+str(tx))
seed=client.write_contract(address=addr, function_name='register_proof', account=acct, args=['https://example.com/','Example Domain','The page title is Example Domain and it states the domain is for use in illustrative examples in documents.',80,55], fees=fees())
print('seed tx',seed,flush=True); print('seed receipt',wait_final(seed))
try: print('proof',client.read_contract(address=addr, function_name='get_proof', args=[1]))
except Exception as e: print('proof read',e)
print('RESULT SiteProof address',addr,'deploy_tx',tx,'seed_tx',seed)
