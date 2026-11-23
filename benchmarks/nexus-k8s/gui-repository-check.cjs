// Read-only browser acceptance; leaves tokens cleared and does not edit retention.
const {execFileSync}=require('node:child_process');
const {mkdirSync,writeFileSync}=require('node:fs');
const {join}=require('node:path');
async function main(){
 const url=process.env.OSA_GUI_URL;
 if(!url||new URL(url).hostname!=='127.0.0.1')throw Error('Explicit loopback GUI URL required');
 const targets=await(await fetch('http://127.0.0.1:19333/json/list')).json();
 const socket=new WebSocket(targets.find(t=>t.type==='page').webSocketDebuggerUrl);
 await new Promise((resolve,reject)=>{socket.onopen=resolve;socket.onerror=reject;});
 let seq=0;const jobs=new Map();
 socket.onmessage=e=>{const m=JSON.parse(e.data),j=jobs.get(m.id);if(j){jobs.delete(m.id);m.error?j.reject(Error(m.error.message)):j.resolve(m.result);}};
 const call=(method,params={})=>new Promise((resolve,reject)=>{const id=++seq;jobs.set(id,{resolve,reject});socket.send(JSON.stringify({id,method,params}));});
 const evaluate=async expression=>{const r=await call('Runtime.evaluate',{expression,awaitPromise:true,returnByValue:true});if(r.exceptionDetails)throw Error('Browser evaluation failed');return r.result.value;};
 const wait=async expression=>{for(let i=0;i<1200;i++){if(await evaluate(expression))return;await new Promise(r=>setTimeout(r,100));}throw Error('GUI timeout');};
 try{
  await call('Page.enable');
  await call('Emulation.setDeviceMetricsOverride',{width:1400,height:1100,deviceScaleFactor:1,mobile:false});
  const documentMarker='repository-'+Date.now();
  await evaluate('window.__repositoryDocumentMarker='+JSON.stringify(documentMarker));
  await call('Page.navigate',{url});
  await wait('window.__repositoryDocumentMarker!=='+JSON.stringify(documentMarker)+' && document.readyState==="complete" && !!document.getElementById("login-form")');
  const secret=JSON.parse(execFileSync('kubectl',['--kubeconfig',join(process.env.TEMP,'osa-cross-cluster','osa-cross.yaml'),'-n','osa','get','secret','osa-secrets','-o','json'],{encoding:'utf8'}));
  const token=Buffer.from(secret.data.OSA_ADMIN_TOKEN,'base64').toString();
  await evaluate('document.getElementById("token").value='+JSON.stringify(token)+';document.getElementById("login-form").requestSubmit()');
  await wait('!document.getElementById("app").hidden');
  await evaluate('[...document.querySelectorAll("nav button")].find(b=>b.textContent==="Репозитории").click()');
  await wait('document.getElementById("content").innerText.includes("osa-cross-pypi") && document.body.innerText.includes("Описание входа")');
  const data=await evaluate('fetch("/api/repositories",{headers:{Authorization:"Bearer "+sessionStorage.getItem("osa-token")}}).then(r=>{if(!r.ok)throw Error("API failed");return r.json()})');
  for(const [name,kind] of [['osa-cross-maven','maven'],['osa-cross-npm','npm'],['osa-cross-docker','image'],['osa-cross-pypi','pypi']]){
   const row=data.routes.find(r=>r.name===name&&r.kind===kind);
   if(!row||!row.origins.includes('observed')||row.downloads<1)throw Error('Missing observed repository '+name);
   if(kind==='pypi'&&!row.origins.includes('configured'))throw Error('Missing configured origin');
  }
  await wait('document.body.innerText.includes("Источник (узел)") && document.body.innerText.includes("Основание")');
  await evaluate('[...document.querySelectorAll("td")].find(n=>n.textContent==="osa-cross-pypi").scrollIntoView({block:"center"})');
  const tagIndex=process.argv.indexOf('--evidence-tag');
  const tag=tagIndex<0?'v14':process.argv[tagIndex+1];
  if(!/^[A-Za-z0-9-]{1,32}$/.test(tag||''))throw Error('Invalid evidence tag');
  const dir=join(__dirname,'ingress-runs','gui-repositories-'+tag);mkdirSync(dir,{recursive:true});
  if(process.argv.includes('--snapshot')){
    if(!Number.isFinite(Date.parse(data.counts_as_of))||data.cache_ttl_seconds!==30)throw Error('Snapshot metadata missing');
    for(const [name,kind] of [['osa-cross-go','go'],['osa-cross-gem','gem'],['osa-cross-nuget','nuget']]){
      if(!data.routes.some(r=>r.name===name&&r.kind===kind&&r.downloads>0))throw Error('New ecosystem absent: '+name);
    }
    await wait('document.getElementById("content").innerText.includes("Точный срез событий:")');
    await evaluate('window.scrollTo(0,0)');
    const shot=await call('Page.captureScreenshot',{format:'png'});writeFileSync(join(dir,'snapshot.png'),Buffer.from(shot.data,'base64'));
  }
  writeFileSync(join(dir,'result.json'),JSON.stringify({pass:true,...data},null,2));
  const shot=await call('Page.captureScreenshot',{format:'png'});writeFileSync(join(dir,'repositories.png'),Buffer.from(shot.data,'base64'));
  console.log('PASS browser repository grouping, configured/observed origins, Maven/npm/PyPI/OCI and screenshot');
 }finally{await evaluate('sessionStorage.removeItem("osa-token")').catch(()=>{});socket.close();}
}
main().catch(e=>{console.error(e.message);process.exitCode=1;});
