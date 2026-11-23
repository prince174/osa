"""Own PG: quarantine invalid jobs while valid work progresses."""
import asyncio,copy,json,sys,uuid
sys.path[:0]=['/test/prototypes','/app']

async def main():
 import asyncpg
 import jvm_job_queue as queue
 import jvm_ingress_link as links
 for _ in range(60):
  try:conn=await asyncpg.connect('postgresql://postgres@127.0.0.1/postgres');break
  except (OSError,asyncpg.CannotConnectNowError):await asyncio.sleep(.25)
 else:raise RuntimeError('Own PG unavailable')
 other=await asyncpg.connect('postgresql://postgres@127.0.0.1/postgres')
 try:
  await conn.execute(queue.SCHEMA)
  def job():return {'version':1,'kind':'jvm','request_id':str(uuid.uuid4()),'origin':'http://fixture.invalid','path':'/fixture.jar','digest':'sha256:'+'a'*64,'source':'http://fixture.invalid/query','trusted_ingress':{'origin':'http://fixture.invalid','path':'/repository/fixture.jar','receipt':{'http_status':200,'registration_status':'204','request_id':uuid.uuid4().hex}}}
  for mutation in ('unknown','boolean_version','credentials','oversized','source_type','receipt_type'):
   invalid=job()
   if mutation=='unknown':invalid['ignored_option']=True
   elif mutation=='boolean_version':invalid['version']=True
   elif mutation=='credentials':invalid['source']='http://user:password@fixture.invalid/query'
   elif mutation=='oversized':invalid['path']='/'+'x'*65536
   elif mutation=='source_type':invalid['source']=123
   else:invalid['trusted_ingress']['receipt']['http_status']=200.0
   try:await queue.enqueue(conn,invalid)
   except ValueError:pass
   else:raise AssertionError('Invalid producer input accepted')
  assert await conn.fetchval('SELECT count(*) FROM jvm_jobs_proto')==0
  bad=[]
  for mutation in ('checksum','schema','identity','endpoint'):
   payload=job();await queue.enqueue(conn,payload);identity=uuid.UUID(payload['request_id']);bad.append(identity)
   if mutation=='checksum':
    await conn.execute("UPDATE jvm_jobs_proto SET payload=jsonb_set(payload,'{path}','\"/changed.jar\"') WHERE id=$1",identity)
    continue
   changed=copy.deepcopy(payload)
   if mutation=='schema':changed={'version':1,'kind':'jvm'}
   elif mutation=='identity':changed['request_id']=str(uuid.uuid4())
   else:changed['source']='javascript:alert(1)'
   encoded,sha=links.checksum(changed)
   await conn.execute('UPDATE jvm_jobs_proto SET payload=$2::jsonb,payload_sha256=$3 WHERE id=$1',identity,encoded,sha)
  forensic=[dict(row) for row in await conn.fetch('SELECT id,payload,payload_sha256 FROM jvm_jobs_proto ORDER BY id')]
  good=job();await queue.enqueue(conn,good)
  answers=await asyncio.gather(queue.claim(conn,'worker-a'),queue.claim(other,'worker-b'))
  assert sum(answer is not None for answer in answers)==1
  selected=next(answer for answer in answers if answer is not None);assert str(selected['id'])==good['request_id']
  assert await conn.fetchval("SELECT count(*) FROM jvm_jobs_proto WHERE state='dead'")==4
  assert await conn.fetchval("SELECT count(*) FROM jvm_job_states_proto WHERE state='dead'")==4
  assert [dict(row) for row in await conn.fetch('SELECT id,payload,payload_sha256 FROM jvm_jobs_proto WHERE id=ANY($1::uuid[]) ORDER BY id',bad)]==forensic
  async with conn.transaction():await queue.complete(conn,selected['id'],selected['token'])
  for _ in range(40):
   payload=job();await queue.enqueue(conn,payload)
   await conn.execute("UPDATE jvm_jobs_proto SET payload=jsonb_set(payload,'{kind}','\"broken\"') WHERE id=$1",uuid.UUID(payload['request_id']))
  later=job();await queue.enqueue(conn,later)
  assert await queue.claim(conn,'bounded-first') is None
  assert await conn.fetchval("SELECT count(*) FROM jvm_jobs_proto WHERE state='dead'")==36
  claimed=await queue.claim(conn,'bounded-second');assert str(claimed['id'])==later['request_id']
  async with conn.transaction():await queue.complete(conn,claimed['id'],claimed['token'])
  assert await queue.claim(conn,'empty') is None
  assert await conn.fetchval("SELECT count(*) FROM jvm_jobs_proto WHERE state='dead'")==44
  assert await conn.fetchval("SELECT count(*) FROM jvm_jobs_proto WHERE state='done'")==2
  print(json.dumps({'pass':True,'invalid_enqueue_refused':True,'checksum_schema_identity_endpoint_quarantined':True,'concurrent_good_claim_once':True,'forensic_payload_preserved':True,'quarantine_bound_per_claim':32,'later_valid_jobs_claimed_and_completed':True,'dead_jobs':44,'queue_done_jobs':2,'scope':'Own PG queue-only synthetic jobs; direct completion, no scans/snapshots/HTTP/live jobs'}))
 finally:await conn.close();await other.close()

asyncio.run(main())
