import json, time
from genlayer_py import create_client, create_account
from genlayer_py.chains import studionet
from genlayer_py.types import TransactionStatus
code=open('contracts/site_proof.py','rb').read()
acct=create_account(); client=create_client(chain=studionet, account=acct)
try:
 client.fund_account(acct.address, 10**19)
except Exception as e: print('fund',e)
def fees():
 e=client.estimate_transaction_fees(); return {'distribution':e['distribution'],'feeValue':e['feeValue']}
def wait_final(tx):
 for i in range(180):
  try:
   r=client.wait_for_transaction_receipt(transaction_hash=tx, status=TransactionStatus.FINALIZED, retries=1, interval=1000)
   print('receipt',tx,r.get('status') if isinstance(r,dict) else r,flush=True); return r
  except Exception as e:
   print('wait retry',i,str(e)[:200],flush=True); time.sleep(10)
 raise RuntimeError('not finalized '+str(tx))
tx=client.deploy_contract(code=code, account=acct, args=[], fees=fees())
print('tx',tx,flush=True); r=wait_final(tx); addr=None
for path in [('consensus_data','leader_receipt',0,'contract_address'),('data','contract_address'),('contract_address',)]:
 try:
  v=r
  for k in path: v=v[k]
  addr=v; break
 except Exception: pass
print('addr',addr,flush=True); assert addr
seed=client.write_contract(address=addr, function_name='register_proof', account=acct, args=['https://example.com/','Example Domain','The page title is Example Domain and it states the domain is for use in illustrative examples in documents.',80,55], fees=fees())
print('seed tx',seed,flush=True); print('seed receipt',wait_final(seed))
print('proof',client.read_contract(address=addr, function_name='get_proof', args=[1]))
print('RESULT SiteProof address',addr,'deploy_tx',tx,'seed_tx',seed)
