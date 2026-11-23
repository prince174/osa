// Browser-only fault injection: hold/fail GET /api/downloads, never ingestion POSTs.
const {execFileSync}=require('node:child_process');
const {mkdirSync,writeFileSync}=require('node:fs');
const {join}=require('node:path');
const pause=ms=>new Promise(r=>setTimeout(r,ms));
async function main(){
 const url=process.env.OSA_GUI_URL;
 if(!url||new URL(url).hostname!=='127.0.0.1')throw Error('Explicit loopback GUI URL required');
 const baseline=process.argv.includes('--baseline');
 const dir=join(__dirname,'ingress-runs',baseline?'gui-settings-baseline-v20':'gui-settings-isolation-v21');mkdirSync(dir,{recursive:true});
 const targets=await(await fetch('http://127.0.0.1:19333/json/list')).json();
 const socket=new WebSocket(targets.find(t=>t.type==='page').webSocketDebuggerUrl);
 await new Promise((resolve,reject)=>{socket.onopen=resolve;socket.onerror=reject;});
 let seq=0,mode='hold',downloadRequests=0;const jobs=new Map(),held=new Set(),fast=new Set(),errors=[];
 const call=(method,params={})=>new Promise((resolve,reject)=>{const id=++seq;jobs.set(id,{resolve,reject});socket.send(JSON.stringify({id,method,params}));});
 socket.onmessage=event=>{
  const m=JSON.parse(event.data),job=jobs.get(m.id);
  if(job){jobs.delete(m.id);m.error?job.reject(Error(m.error.message)):job.resolve(m.result);}
  if(m.method==='Network.responseReceived'){
   const p=new URL(m.params.response.url).pathname;
   if(m.params.response.status===200&&['/api/policy','/api/feeds','/api/retention','/api/image-results'].includes(p))fast.add(p);
  }
  if(m.method==='Fetch.requestPaused'){
   const p=m.params;
   if(p.request.method==='GET'&&new URL(p.request.url).pathname==='/api/downloads'){
    downloadRequests++;
    if(mode==='hold'){held.add(p.requestId);return;}
   }
   call('Fetch.continueRequest',{requestId:p.requestId}).catch(e=>errors.push(e.message));
  }
 };
 const evaluate=async expression=>{const r=await call('Runtime.evaluate',{expression,awaitPromise:true,returnByValue:true});if(r.exceptionDetails)throw Error('Browser evaluation failed');return r.result.value;};
 const until=async(fn,ms=10000)=>{const end=Date.now()+ms;while(Date.now()<end){if(await fn())return;await pause(100);}throw Error('Browser condition timeout');};
 const wait=(expression,ms)=>until(()=>evaluate(expression),ms);
 const intake='[...document.querySelectorAll("section")].find(s=>s.querySelector("h3")?.textContent==="Регистрация перед Nexus")';
 const details='('+intake+').querySelector("details")';
 const controls='!![...document.querySelectorAll("label")].find(l=>l.textContent.includes("Результаты образов по digest"))?.querySelector("input")';
 const fail=async()=>{const requestId=[...held][0];if(!requestId)throw Error('No held counter request');held.delete(requestId);await call('Fetch.fulfillRequest',{requestId,responseCode:503,responseHeaders:[{name:'Content-Type',value:'text/plain'}],body:Buffer.from('Fixture counter unavailable').toString('base64')});};
 const screenshot=async name=>{const m=await call('Page.getLayoutMetrics');const shot=await call('Page.captureScreenshot',{format:'png',captureBeyondViewport:true,clip:{x:0,y:0,width:1400,height:Math.ceil(m.cssContentSize.height),scale:1}});writeFileSync(join(dir,name),Buffer.from(shot.data,'base64'));};
 try{
  await call('Page.enable');await call('Network.enable');
  await call('Fetch.enable',{patterns:[{urlPattern:url+'api/downloads',requestStage:'Request'}]});
  await call('Emulation.setDeviceMetricsOverride',{width:1400,height:1100,deviceScaleFactor:1,mobile:false});
  const marker='settings-'+Date.now();await evaluate('window.__settingsDocumentMarker='+JSON.stringify(marker));
  await call('Page.navigate',{url});
  await wait('window.__settingsDocumentMarker!=='+JSON.stringify(marker)+' && document.readyState==="complete" && !!document.getElementById("login-form")');
  const secret=JSON.parse(execFileSync('kubectl',['--kubeconfig',join(process.env.TEMP,'osa-cross-cluster','osa-cross.yaml'),'-n','osa','get','secret','osa-secrets','-o','json'],{encoding:'utf8'}));
  const token=Buffer.from(secret.data.OSA_ADMIN_TOKEN,'base64').toString();
  await evaluate('document.getElementById("token").value='+JSON.stringify(token)+';document.getElementById("login-form").requestSubmit()');
  await wait('!document.getElementById("app").hidden');
  const started=Date.now();
  await evaluate('[...document.querySelectorAll("nav button")].find(b=>b.textContent==="Настройки").click()');
  await until(()=>fast.size===4);
  if(baseline){
   await until(()=>held.size===1);await pause(1500);
   if(await evaluate(controls))throw Error('Baseline unexpectedly rendered controls');
   await fail();await wait('document.getElementById("error").innerText.includes("Fixture counter unavailable")');
   writeFileSync(join(dir,'result.json'),JSON.stringify({pass:true,baseline_block_reproduced:true,fast_endpoints_completed:4,held_download_requests:downloadRequests,controls_visible:false},null,2));
   console.log('PASS baseline: counter request blocks settings despite four completed APIs');return;
  }
  await wait(controls);const controlsMs=Date.now()-started;
  await pause(250);if(downloadRequests!==0)throw Error('Settings fetched counters before panel expansion');
  await evaluate(details+'.open=true');await until(()=>held.size===1);
  await pause(1500);
  if(!await evaluate(controls+' && ![...document.querySelectorAll("label")].find(l=>l.textContent.includes("Результаты образов по digest")).querySelector("input").disabled'))throw Error('Pending counters disable settings');
  await screenshot('pending-counters.png');
  await fail();await wait('document.body.innerText.includes("Статистика временно недоступна")');
  if(!await evaluate(controls+' && !document.getElementById("error").textContent'))throw Error('Counter failure affected settings');
  await screenshot('failed-counters.png');
  mode='pass';
  await evaluate('[...('+intake+').querySelectorAll("button")].find(b=>b.textContent==="Повторить загрузку").click()');
  await wait('('+intake+').innerText.includes("Попытки загрузки")',120000);
  const actual=await evaluate('fetch("/api/downloads",{headers:{Authorization:"Bearer "+sessionStorage.getItem("osa-token")}}).then(r=>{if(!r.ok)throw Error("Counter readback failed");return r.json()})');
  if(!Number.isFinite(actual.total)||actual.total<1)throw Error('No real counter data');
  await screenshot('actual-counters.png');
  await evaluate(details+'.open=false');await pause(150);mode='hold';
  await evaluate(details+'.open=true');await until(()=>held.size===1);
  await evaluate('[...document.querySelectorAll("nav button")].find(b=>b.textContent==="Сканы").click()');
  await wait('document.getElementById("title").textContent==="Сканы"');
  await fail();await pause(500);
  if(!await evaluate('document.getElementById("title").textContent==="Сканы" && !document.getElementById("error").textContent && !document.body.innerText.includes("Fixture counter unavailable")'))throw Error('Late counter response affected another tab');
  if(errors.length)throw Error('Interception cleanup error');
  writeFileSync(join(dir,'result.json'),JSON.stringify({pass:true,controls_render_ms:controlsMs,no_counter_request_before_expansion:true,controls_available_during_pending_and_503:true,real_retry:{total:actual.total,resolved:actual.resolved,errors:actual.errors,counts_as_of:actual.counts_as_of},late_response_ignored:true,retention_values_not_modified:true},null,2));
  console.log('PASS lazy settings: controls '+controlsMs+' ms; pending/503 isolated; real retry and late navigation response verified');
 }finally{
  for(const requestId of held)await call('Fetch.continueRequest',{requestId}).catch(()=>{});
  await call('Fetch.disable').catch(()=>{});
  await evaluate('sessionStorage.removeItem("osa-token")').catch(()=>{});
  socket.close();
 }
}
main().catch(e=>{console.error(e.message);process.exitCode=1;});
