"""Isolated real Nginx auth_request fault checks. No corporate/test Nexus changes."""
import asyncio,json,subprocess,time,uuid,urllib.request,urllib.error,hashlib,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
async def server():
 from aiohttp import web
 calls={'osa':0,'post':0}
 async def nexus(request):
  if request.path=='/__stats':return web.json_response(calls)
  if request.path.endswith('/auth'):return web.Response(status=401,headers={'WWW-Authenticate':'Basic realm="fixture"'})
  if request.path.endswith('/forbidden'):return web.Response(status=403)
  if request.path.endswith('/query'):return web.Response(body=request.query_string.encode())
  if request.path.endswith('/authorization'):return web.Response(body=request.headers.get('Authorization','').encode())
  if request.method in ('POST','PUT'):
   calls['post']+=1
   body=await request.read()
   if request.path.endswith('/upload-reset'):
    request.transport.abort()
    return web.Response(status=503)
   return web.Response(status=201,body=body)
  if request.path.endswith('/truncated'):
   response=web.StreamResponse(headers={'Content-Length':'100'})
   await response.prepare(request)
   await response.write(b'partial')
   request.transport.abort()
   return response
  if request.headers.get('Range')=='bytes=0-6':return web.Response(status=206,body=b'fixture',headers={'Content-Range':'bytes 0-6/16'})
  return web.Response(body=b'fixture-artifact')
 async def osa(request):
  calls['osa']+=1
  if request.path.endswith('slow'):await asyncio.sleep(10)
  if request.path.endswith('reset'):
   request.transport.abort()
   return web.Response(status=503)
  return web.Response(status=503)
 for port,handler in ((8080,nexus),(8081,osa)):
  app=web.Application(client_max_size=8*1024*1024);app.router.add_route('*','/{path:.*}',handler);runner=web.AppRunner(app);await runner.setup();await web.TCPSite(runner,'0.0.0.0',port).start()
 print('READY',flush=True);await asyncio.Event().wait()
def client():
 results=[]
 for path in ('/baseline','/strict/fail','/strict/slow','/strict/down','/strict/reset','/direct/fail','/direct/slow','/direct/down','/direct/reset'):
  start=time.monotonic()
  try:
   with urllib.request.urlopen('http://127.0.0.1:8088'+path,timeout=3) as response:status=response.status;body=response.read()
  except urllib.error.HTTPError as error:status=error.code;body=error.read()
  results.append({'path':path,'status':status,'milliseconds':round((time.monotonic()-start)*1000,2),'sha256':hashlib.sha256(body).hexdigest()})
 assert all(r['status']==500 for r in results if '/strict/' in r['path'])
 expected=hashlib.sha256(b'fixture-artifact').hexdigest()
 assert all(r['status']==200 and r['sha256']==expected for r in results if '/strict/' not in r['path'])
 extra={}
 if '--availability-template' in sys.argv:
  def request(path,port=8089,method='GET',data=None,headers=None):
   try:
    with urllib.request.urlopen(urllib.request.Request('http://127.0.0.1:'+str(port)+path,method=method,data=data,headers=headers or {}),timeout=3) as r:return r.status,r.read(),dict(r.headers)
   except urllib.error.HTTPError as e:return e.code,e.read(),dict(e.headers)
  before=json.loads(request('/__stats')[1])['osa']
  for port in (8089,8090):
   status,body,headers=request('/artifact',port);assert status==200 and hashlib.sha256(body).hexdigest()==expected
   assert headers['X-OSA-Observation-Mode']=='availability-first'
   assert request('/auth',port)[0]==401 and 'WWW-Authenticate' in request('/auth',port)[2]
   assert request('/forbidden',port)[0]==403
  assert request('/query?v=1&label=two')[1]==b'v=1&label=two'
  assert request('/authorization',headers={'Authorization':'Bearer test-only-client-identity'})[1]==b'Bearer test-only-client-identity'
  status,body,headers=request('/range',headers={'Range':'bytes=0-6'});assert status==206 and body==b'fixture' and headers['Content-Range']=='bytes 0-6/16'
  status,body,headers=request('/artifact',method='HEAD');assert status==200 and not body and headers['Content-Length']=='16'
  assert request('/upload',method='POST',data=b'upload-once')[:2]==(201,b'upload-once')
  # Ordinary artifacts exceed Nginx's default 1 MiB request limit.
  large=b'x'*(2*1024*1024)
  for port in (8089,8090):
   assert request('/large-upload',port,method='POST',data=large)[:2]==(201,large)
  # The upstream must receive upload headers before the full body arrives.
  import http.client
  for port,chunked in ((8089,False),(8090,False),(8089,True),(8090,True)):
   prior=json.loads(request('/__stats')[1])['post']
   connection=http.client.HTTPConnection('127.0.0.1',port,timeout=3)
   try:
    connection.putrequest('PUT' if chunked else 'POST','/stream-upload')
    connection.putheader('Transfer-Encoding','chunked') if chunked else connection.putheader('Content-Length',str(len(large)))
    connection.endheaders()
    def send_piece(piece):
     connection.send((format(len(piece),'x').encode()+b'\r\n'+piece+b'\r\n') if chunked else piece)
    send_piece(large[:65536])
    started=False
    for _ in range(20):
     if json.loads(request('/__stats')[1])['post']==prior+1:
      started=True;break
     time.sleep(.05)
    assert started,'Ingress buffered upload before contacting upstream'
    send_piece(large[65536:])
    if chunked:connection.send(b'0\r\n\r\n')
    response=connection.getresponse()
    assert response.status==201 and response.read()==large
   finally:connection.close()
  # Lost upload response must not cause a second upstream execution.
  assert request('/upload-reset',method='POST',data=b'upload-never-replay')[0]==502
  import http.client
  truncated_rejected=False
  try:request('/truncated')
  except http.client.IncompleteRead:truncated_rejected=True
  assert truncated_rejected,'Partial artifact was accepted as complete'
  after=json.loads(request('/__stats')[1]);assert after['osa']==before and after['post']==8
  extra={'actual_availability_template':True,'auth_401_403_preserved':True,'query_authorization_range_head_preserved':True,'post_forwarded_once':True,'additional_osa_calls':0,'chunked_put_streaming_both_entrances':True,'upload_streaming_both_entrances':True,'large_upload_both_entrances':True,'failed_post_not_replayed':True,'truncated_artifact_rejected':True}
 print(json.dumps({'pass':True,'results':results,**extra,'scope':'Synthetic Nexus fixture + actual Nginx; real Nexus/cold-cache/token flow not covered'}))
def host():
 available='--availability-template' in sys.argv
 out=ROOT/'test-results'/(('nexus-sla-availability-' if available else 'nexus-sla-fault-')+time.strftime('%Y%m%d-%H%M%S')+'-'+uuid.uuid4().hex[:8]);out.mkdir(parents=True,exist_ok=False)
 locations=['location /baseline { proxy_pass http://127.0.0.1:8080; }','location /direct/ { add_header X-OSA-Mode availability-direct; proxy_pass http://127.0.0.1:8080; }']
 for mode in ('fail','slow','down','reset'):
  locations.append('location /strict/'+mode+' { auth_request /register_'+mode+'; proxy_pass http://127.0.0.1:8080; }')
  port=8099 if mode=='down' else 8081
  locations.append('location = /register_'+mode+' { internal; proxy_pass http://127.0.0.1:'+str(port)+'/osa/'+mode+'; proxy_connect_timeout 200ms; proxy_read_timeout 200ms; }')
 template=''
 if available:
  template=(ROOT/'deploy/nginx-nexus-availability.conf.template').read_text(encoding='utf-8-sig').replace('${NEXUS_PACKAGES_UPSTREAM}','127.0.0.1:8080').replace('${NEXUS_DOCKER_UPSTREAM}','127.0.0.1:8080').replace('listen 80;','listen 8089;').replace('listen 5501;','listen 8090;')
 config=out/'nginx.conf';config.write_text('events {}\nhttp { server { listen 8088; '+''.join(locations)+' } '+template+' }')
 suffix=uuid.uuid4().hex[:10];owned=[]
 def docker(*args,**kw):return subprocess.run(['docker',*args],capture_output=True,text=True,check=True,**kw)
 try:
  fixture='osa-sla-fixture-'+suffix;proxy='osa-sla-nginx-'+suffix
  docker('run','-d','--name',fixture,'--label','osa.test=nexus-sla','--cpus','1','--memory','128m','-v',str(ROOT)+':/repo:ro','--entrypoint','python','osa-proxy:autotest-current','/repo/tests/nexus_sla_faults.py','--server');owned.append(fixture)
  for _ in range(60):
   if 'READY' in docker('logs',fixture).stdout:break
   time.sleep(.1)
  docker('run','-d','--name',proxy,'--label','osa.test=nexus-sla','--network','container:'+fixture,'--memory','128m','-v',str(config)+':/etc/nginx/nginx.conf:ro','nginx:1.28-alpine');owned.append(proxy)
  time.sleep(.5)
  result=docker('exec',fixture,'python','/repo/tests/nexus_sla_faults.py','--client',*(['--availability-template'] if available else []))
  (out/'result.json').write_text(result.stdout);(out/'nginx.log').write_text(docker('logs',proxy).stderr)
  print(result.stdout)
 finally:
  for name in reversed(owned):
   assert json.loads(docker('inspect',name).stdout)[0]['Config']['Labels'].get('osa.test')=='nexus-sla'
   docker('stop',name);docker('rm',name)
if __name__=='__main__':
 if '--server' in sys.argv:asyncio.run(server())
 elif '--client' in sys.argv:client()
 else:host()
