const {execFileSync}=require('node:child_process');
const {writeFileSync,mkdirSync,readFileSync}=require('node:fs');
const {join}=require('node:path');

const pause=ms=>new Promise(resolve=>setTimeout(resolve,ms));
async function main(){
  const targets=await (await fetch('http://127.0.0.1:19333/json/list')).json();
  const socket=new WebSocket(targets.find(t=>t.type==='page').webSocketDebuggerUrl);
  await new Promise((resolve,reject)=>{socket.onopen=resolve;socket.onerror=reject;});
  let sequence=0;
  const pending=new Map();
  const tracing=process.argv.includes('--trace-navigation');
  const trace=[];const started=new Map();let outcome='running';
  socket.onmessage=event=>{
    const message=JSON.parse(event.data);
    if(tracing&&message.method==='Network.requestWillBeSent'){
      const p=message.params;const path=new URL(p.request.url).pathname;
      if(path.startsWith('/api/')){started.set(p.requestId,p.timestamp);trace.push({event:'request',id:p.requestId,path,time:p.timestamp});}
    }
    if(tracing&&message.method==='Network.responseReceived'&&started.has(message.params.requestId)){
      const p=message.params;trace.push({event:'response',id:p.requestId,status:p.response.status,ms:Math.round((p.timestamp-started.get(p.requestId))*1000)});
    }
    if(tracing&&message.method==='Page.lifecycleEvent')trace.push({event:'lifecycle',name:message.params.name,time:message.params.timestamp});
    const job=pending.get(message.id);
    if(job){pending.delete(message.id);message.error?job.reject(new Error(message.error.message)):job.resolve(message.result);}
  };
  const call=(method,params={})=>new Promise((resolve,reject)=>{
    const id=++sequence;pending.set(id,{resolve,reject});socket.send(JSON.stringify({id,method,params}));
  });
  const evaluate=async expression=>{
    const response=await call('Runtime.evaluate',{expression,awaitPromise:true,returnByValue:true});
    if(response.exceptionDetails)throw new Error('Browser evaluation failed');
    return response.result.value;
  };
  const wait=async (expression,timeoutMs=10000)=>{for(let i=0;i<Math.ceil(timeoutMs/100);i++){if(await evaluate(expression))return;await pause(100);}throw new Error('GUI condition timed out: '+expression.slice(0,80));};
  let original;
  try{
    await call('Page.enable');
    if(tracing){await call('Network.enable');await call('Page.setLifecycleEventsEnabled',{enabled:true});}
    await call('Emulation.setDeviceMetricsOverride',{width:1400,height:1100,deviceScaleFactor:1,mobile:false});
    const guiUrl=process.env.OSA_GUI_URL || 'http://127.0.0.1:18581/';
    if(new URL(guiUrl).hostname!=='127.0.0.1')throw Error('GUI test requires an explicit local port-forward');
    const navigationMarker='navigate-'+Date.now();
    await evaluate('window.__osaGuiNavigationMarker='+JSON.stringify(navigationMarker));
    await call('Page.navigate',{url:guiUrl});
    await wait('window.__osaGuiNavigationMarker!=='+JSON.stringify(navigationMarker)+' && document.readyState === "complete"');
    const config=join(process.env.TEMP,'osa-cross-cluster','osa-cross.yaml');
    const secret=JSON.parse(execFileSync('kubectl',['--kubeconfig',config,'-n','osa','get','secret','osa-secrets','-o','json'],{encoding:'utf8'}));
    const token=Buffer.from(secret.data.OSA_ADMIN_TOKEN,'base64').toString();
    await evaluate('sessionStorage.setItem("osa-token",'+JSON.stringify(token)+')');
    const documentMarker='reload-'+Date.now();
    await evaluate('window.__osaGuiDocumentMarker='+JSON.stringify(documentMarker));
    await call('Page.reload');
    if(tracing)trace.push({event:'reload_return',old_document:await evaluate('window.__osaGuiDocumentMarker==='+JSON.stringify(documentMarker))});
    await wait('window.__osaGuiDocumentMarker!=='+JSON.stringify(documentMarker)+' && document.readyState==="complete"');
    await wait('document.getElementById("app") && !document.getElementById("app").hidden');
    if(process.argv.includes('--unmapped-run')){
      const run=process.argv[process.argv.indexOf('--unmapped-run')+1];
      if(!/^[A-Za-z0-9-]{1,44}$/.test(run||''))throw Error('Invalid run');
      const fixture=JSON.parse(readFileSync(join(__dirname,'ingress-runs',run,'package-evidence.json'),'utf8'));
      if(!fixture.unknown||fixture.unknown.scan_created!==false)throw Error('Missing unknown archive receipt');
      const paginationFixture=process.argv.includes('--pagination-fixture');
      if(paginationFixture)await evaluate('(()=>{window.__osaOriginalFetch=window.fetch;const fixture='+JSON.stringify(fixture.unknown)+';window.__osaPaginationCalls=[];window.fetch=(input,options)=>{const u=new URL(typeof input==="string"?input:input.url,location.href);if(u.pathname!=="/api/unmapped-downloads")return window.__osaOriginalFetch(input,options);const cursor=u.searchParams.get("before");window.__osaPaginationCalls.push(cursor);const page=cursor===null?0:cursor==="fixture-1"?1:2;const items=Array.from({length:page===2?5:100},(_,i)=>({id:page===0&&i===0?fixture.id:"fixture-"+(page*100+i),date:new Date().toISOString(),uri:page===0&&i===0?fixture.uri:"/fixture/"+(page*100+i),repository:"browser-fixture",error:"composer_binding_missing"}));return Promise.resolve(new Response(JSON.stringify({items,limit:100,has_more:page<2,next_cursor:page<2?"fixture-"+(page+1):null}),{status:200,headers:{"Content-Type":"application/json"}}));};})()');
      await evaluate('[...document.querySelectorAll("nav button")].find(b=>b.textContent==="Без координат").click()');
      await wait('document.body.innerText.includes('+JSON.stringify(fixture.unknown.id)+')');
      const row=await evaluate('(()=>{const r=[...document.querySelectorAll("tr")].find(r=>r.innerText.includes('+JSON.stringify(fixture.unknown.id)+'));return {text:r.innerText,links:r.querySelectorAll("a").length};})()');
      if(!row.text.includes(fixture.unknown.uri)||!row.text.includes('Нет привязки Composer: анализ не выполнялся')||row.links!==0)throw Error('Unknown archive GUI mismatch');
      if(paginationFixture){
        for(const size of [100,5]){
          await evaluate('[...document.querySelectorAll("button")].find(b=>b.textContent==="Более старые").click()');
          await wait('document.querySelectorAll("tbody tr").length==='+size+' && document.body.innerText.includes("К последним")');
        }
        if(await evaluate('[...document.querySelectorAll("button")].some(b=>b.textContent==="Более старые")'))throw Error('End page still has next');
        await evaluate('[...document.querySelectorAll("button")].find(b=>b.textContent==="К последним").click()');
        await wait('document.body.innerText.includes('+JSON.stringify(fixture.unknown.id)+')');
        const calls=await evaluate('window.__osaPaginationCalls');
        if(JSON.stringify(calls)!==JSON.stringify([null,'fixture-1','fixture-2',null]))throw Error('Unexpected pagination requests');
      }
      const directory=join(__dirname,'ingress-runs',run,'gui-unmapped');mkdirSync(directory,{recursive:true});
      writeFileSync(join(directory,paginationFixture?'pagination-browser.json':'result.json'),JSON.stringify({pass:true,row,scan_link_absent:true,browser_fixture:paginationFixture,pages:paginationFixture?[100,100,5]:undefined},null,2));
      const shot=await call('Page.captureScreenshot',{format:'png'});writeFileSync(join(directory,paginationFixture?'pagination-browser.png':'unmapped.png'),Buffer.from(shot.data,'base64'));
      outcome='pass';console.log('PASS unknown Composer URI, UUID, reason; no scan link');return;
    }
    await evaluate('[...document.querySelectorAll("nav button")].find(b=>b.textContent==="Настройки").click()');
    await wait('document.body.innerText.includes("Хранение и очистка")');
    console.log('GUI settings loaded');
    original=await evaluate('fetch("/api/retention",{headers:{Authorization:"Bearer "+sessionStorage.getItem("osa-token")}}).then(r=>r.json())');
    console.log('GUI original settings read');
    const updated=original.image_days===3650?3649:original.image_days+1;
    await evaluate('(()=>{const label=[...document.querySelectorAll("label")].find(l=>l.textContent.includes("Результаты образов по digest"));const input=label.querySelector("input");input.value='+updated+';input.closest("form").querySelector("button").click();})()');
    console.log('GUI save submitted');
    await wait('fetch("/api/retention",{headers:{Authorization:"Bearer "+sessionStorage.getItem("osa-token")}}).then(r=>r.json()).then(d=>d.image_days==='+updated+')');
    const restored={enabled:original.enabled,image_days:original.image_days,event_days:original.event_days,log_days:original.log_days,audit_days:original.audit_days};
    await evaluate('fetch("/api/retention",{method:"PUT",headers:{Authorization:"Bearer "+sessionStorage.getItem("osa-token"),"Content-Type":"application/json"},body:'+JSON.stringify(JSON.stringify(restored))+'}).then(r=>{if(!r.ok)throw Error("restore failed");return true;})');
    await evaluate('document.getElementById("refresh").click()');
    await wait('document.body.innerText.includes("Регистрация перед Nexus")');
    await wait('Number([...document.querySelectorAll("label")].find(l=>l.textContent.includes("Результаты образов по digest")).querySelector("input").value)==='+original.image_days);
    const native=process.argv.includes('--native');
    const pythonImage=process.argv.includes('--python-image');
    const artifactMode=process.argv.includes('--artifact-run');
    const runIndex=process.argv.indexOf(artifactMode?'--artifact-run':'--oci-run');
    const ociRun=runIndex<0?null:process.argv[runIndex+1];
    if(runIndex>=0&&!/^[A-Za-z0-9-]{1,44}$/.test(ociRun||''))throw Error('Invalid OCI run');
    const imageControl=pythonImage||Boolean(ociRun);
    const tagIndex=process.argv.indexOf('--evidence-tag');
    const evidenceTag=tagIndex<0?'':process.argv[tagIndex+1];
    if(tagIndex>=0&&!/^[A-Za-z0-9-]{1,32}$/.test(evidenceTag||''))throw Error('Invalid evidence tag');
    const directory=join(__dirname,'ingress-runs',(ociRun?'gui-'+ociRun:pythonImage?'gui-python':native?'gui-native':'gui')+(evidenceTag?'-'+evidenceTag:''));mkdirSync(directory,{recursive:true});
    const metrics=await call('Page.getLayoutMetrics');
    const screenshot=await call('Page.captureScreenshot',{format:'png',captureBeyondViewport:true,clip:{x:0,y:0,width:1400,height:Math.ceil(metrics.cssContentSize.height),scale:1}});
    writeFileSync(join(directory,'settings.png'),Buffer.from(screenshot.data,'base64'));
    const fixturePath=ociRun?join(__dirname,'ingress-runs',ociRun,artifactMode?'package-evidence.json':'inventory-evidence.json'):pythonImage?join(__dirname,'ingress-runs','python-purl-20261120-a','purl-evidence.json'):join(__dirname,'ingress-runs','functional',native?'maven-native-executable.json':'maven-npm-db.json');
    const fixture=JSON.parse(readFileSync(fixturePath,'utf8'));
    const regression={rows:imageControl?[fixture]:native?fixture.receipts:fixture.rows};
    const verifiedReports=[];
    for(const row of regression.rows){
      await evaluate('location.hash="report-'+row.scan_id+'"');
      await wait('document.getElementById("title").textContent.includes("№'+row.scan_id+'") && document.body.innerText.includes('+JSON.stringify(row.subject)+') && document.body.innerText.includes("История оценки политик")');
      const report=await evaluate('fetch("/api/reports/'+row.scan_id+'",{headers:{Authorization:"Bearer "+sessionStorage.getItem("osa-token")}}).then(r=>r.json())');
      if(report.state!=='done'||report.findings.length!==row.findings)throw Error('GUI report did not match PostgreSQL');
      if(!report.findings.length)await wait('document.body.innerText.includes("Находок в сохранённом результате: 0.")');
      if(report.counts)await wait('document.body.innerText.includes('+JSON.stringify('Находки: '+report.counts.finding_records+' записей')+')');
      if(report.kind==='image'&&report.counts&&(report.counts.findings_without_target||report.counts.inventory_without_target))await wait('document.body.innerText.includes("Target отсутствует:")');
      if(process.argv.includes('--require-targets')){
        const target=report.inventory.find(p=>p.target)?.target;
        if(!target)throw Error('Report has no inventory Target');
        await wait('document.body.innerText.includes('+JSON.stringify(target)+')');
      }
      verifiedReports.push({id:row.scan_id,subject:row.subject,findings:row.findings,counts:report.counts});
      if(process.argv.includes('--require-rpm-evr')){
        const packages=report.inventory.filter(p=>(p.purl||'').startsWith('pkg:rpm/'));
        if(!packages.length||packages.some(p=>!p.base_version||!p.release||!Number.isInteger(p.epoch)))throw Error('RPM metadata missing');
        for(const p of packages){
          const expected=(p.epoch?p.epoch+':':'')+p.base_version+'-'+p.release;
          if(p.version!==expected)throw Error('RPM EVR differs from source fields');
          await wait('document.body.innerText.includes('+JSON.stringify(p.version)+')');
        }
        verifiedReports[verifiedReports.length-1].rpm_evr_records=packages.length;
      }
      if(process.argv.includes('--malware-eligibility')){
        const coverage=report.image_malware_eligibility;
        if(!coverage||coverage.eligible_records+coverage.unsupported_records+coverage.without_purl_records!==report.inventory.length)throw Error('MAL applicability counters inconsistent');
        await wait('document.body.innerText.includes("Применимость проверки известного ВПО") && document.body.innerText.includes('+JSON.stringify(coverage.eligible_unique_purls+' разных PURL ('+coverage.eligible_records+' записей)')+')');
        verifiedReports[verifiedReports.length-1].image_malware_eligibility=coverage;
      }
      if(process.argv.includes('--require-file-paths')){
        const path=report.inventory.find(p=>p.file_path)?.file_path;
        if(!path)throw Error('Report has no inventory file path');
        await wait('document.body.innerText.includes('+JSON.stringify('Файл: '+path)+')');
        for(const finding of report.findings.filter(f=>f.file_path))await wait('document.body.innerText.includes('+JSON.stringify('Файл: '+finding.file_path)+')');
      }
      if(imageControl){
        if(report.inventory.length!==fixture.inventory_count)throw Error('Image inventory count differs');
        for(const pkg of fixture.ecosystem_packages||fixture.python_packages)await wait('document.body.innerText.includes('+JSON.stringify(pkg.purl)+')');
      }
    }
    if(native){
      const reportScreenshot=await call('Page.captureScreenshot',{format:'png'});
      writeFileSync(join(directory,'native-report.png'),Buffer.from(reportScreenshot.data,'base64'));
    }
    if(imageControl){
      await evaluate('window.scrollTo(0,0)');
      const reportScreenshot=await call('Page.captureScreenshot',{format:'png'});
      writeFileSync(join(directory,artifactMode?'package-report.png':'image-report.png'),Buffer.from(reportScreenshot.data,'base64'));
      await evaluate('[...document.querySelectorAll("h2,h3")].find(h=>h.textContent==="Инвентарь").scrollIntoView()');
      const inventoryScreenshot=await call('Page.captureScreenshot',{format:'png'});
      writeFileSync(join(directory,artifactMode?'package-inventory.png':ociRun?'image-inventory.png':'python-inventory.png'),Buffer.from(inventoryScreenshot.data,'base64'));
      const purlPrefix='pkg:'+(fixture.purl_type||'pypi')+'/';
      await evaluate('[...document.querySelectorAll("code")].find(c=>c.textContent.startsWith('+JSON.stringify(purlPrefix)+')).closest("tr").scrollIntoView()');
      const pythonScreenshot=await call('Page.captureScreenshot',{format:'png'});
      writeFileSync(join(directory,ociRun?'ecosystem-packages.png':'python-packages.png'),Buffer.from(pythonScreenshot.data,'base64'));
    }
    if(artifactMode&&['maven','pypi','go','gem','nuget','cargo','composer'].includes(fixture.kind)){
      await evaluate('[...document.querySelectorAll("nav button")].find(b=>b.textContent==="Репозитории").click()');
      const [defaultRepoName,repoType,minDownloads]={maven:['osa-cross-maven','Java',2],pypi:['osa-cross-pypi','Python',3],go:['osa-cross-go','Go',2],gem:['osa-cross-gem','Ruby',2],nuget:['osa-cross-nuget','.NET',2],cargo:['osa-cross-cargo','Rust',2],composer:['osa-cross-composer','PHP',2]}[fixture.kind];
      const repoName=fixture.repository || defaultRepoName;
      await wait('document.getElementById("content").innerText.includes('+JSON.stringify(repoName)+')',120000);
      const repos=await evaluate('fetch("/api/repositories",{headers:{Authorization:"Bearer "+sessionStorage.getItem("osa-token")}}).then(r=>r.json())');
      const repo=repos.routes.find(r=>r.name===repoName);
      if(!repo||repo.type!==repoType||repo.downloads<minDownloads)throw Error('Artifact repository usage not shown');
      if(process.argv.includes('--repository-snapshot')){
        if(!Number.isFinite(Date.parse(repos.counts_as_of))||repos.cache_ttl_seconds!==30)throw Error('Repository snapshot metadata missing');
        await wait('document.getElementById("content").innerText.includes("Точный срез событий:")');
        writeFileSync(join(directory,'repository-snapshot.json'),JSON.stringify({pass:true,...repos},null,2));
        await evaluate('window.scrollTo(0,0)');
        const snapshotShot=await call('Page.captureScreenshot',{format:'png'});writeFileSync(join(directory,'repository-snapshot.png'),Buffer.from(snapshotShot.data,'base64'));
      }
      if(process.argv.includes('--repository-inventory')){
        if(!repo.origins.includes('configured')||!repo.origins.includes('observed'))throw Error('Configured/observed repository origins missing');
        for(const [name,kind] of [['osa-cross-maven','maven'],['osa-cross-npm','npm'],['osa-cross-docker','image']]){
          if(!repos.routes.some(r=>r.name===name&&r.kind===kind&&r.downloads>0&&r.origins.includes('observed')))throw Error('Ingress repository absent: '+name);
        }
        await wait('document.body.innerText.includes("Основание") && document.body.innerText.includes("Описание входа") && document.body.innerText.includes("Источник (узел)")');
        writeFileSync(join(directory,'repository-inventory.json'),JSON.stringify({pass:true,routes:repos.routes},null,2));
      }
      await evaluate('[...document.querySelectorAll("td")].find(c=>c.textContent==='+JSON.stringify(repoName)+').scrollIntoView({block:"center"})');
      writeFileSync(join(directory,fixture.kind+'-repository.json'),JSON.stringify({pass:true,repository:repo},null,2));
      const shot=await call('Page.captureScreenshot',{format:'png'});writeFileSync(join(directory,fixture.kind+'-repository.png'),Buffer.from(shot.data,'base64'));
    }
    if(process.argv.includes('--purl-scheduler')){
      await evaluate('[...document.querySelectorAll("nav button")].find(b=>b.textContent==="Планировщики").click()');
      await wait('document.body.innerText.includes("OSV / OpenSSF · PURL компонентов образов")');
      await wait('document.body.innerText.includes("Кэш OSV в PostgreSQL")');
      const cache=await evaluate('fetch("/api/feeds/cache",{headers:{Authorization:"Bearer "+sessionStorage.getItem("osa-token")}}).then(r=>r.json())');
      if(!Array.isArray(cache)||cache.some(row=>row.total!==row.fresh+row.expired||row.backoff>row.expired||row.eligible>row.expired))throw Error('Cache counters are inconsistent');
      const status=await evaluate('fetch("/api/schedulers",{headers:{Authorization:"Bearer "+sessionStorage.getItem("osa-token")}}).then(r=>r.json()).then(rows=>rows.find(r=>r.name==="osv-image-purls"))');
      if(!status||!['idle','success'].includes(status.state)||!status.finished_at||!status.next_at)throw Error('PURL scheduler has not completed successfully');
      writeFileSync(join(directory,'purl-scheduler.json'),JSON.stringify({pass:true,status,cache},null,2));
      const schedulerScreenshot=await call('Page.captureScreenshot',{format:'png'});
      writeFileSync(join(directory,'purl-scheduler.png'),Buffer.from(schedulerScreenshot.data,'base64'));
    }
    if(process.argv.includes('--statistics')){
      await evaluate('[...document.querySelectorAll("nav button")].find(b=>b.textContent==="Статистика").click()');
      await wait('document.body.innerText.includes("Уникальные сочетания компонента и ID") && document.body.innerText.includes("Различные ID находок")');
      const data=await evaluate('fetch("/api/statistics",{headers:{Authorization:"Bearer "+sessionStorage.getItem("osa-token")}}).then(r=>r.json())');
      const raw=new Map(data.filter(r=>r.category==='findings').map(r=>[r.name,r.count]));
      const unique=data.filter(r=>r.category==='findings_unique');
      if(!unique.length||unique.some(r=>r.count>(raw.get(r.name)||0)))throw Error('Unique statistics exceed raw counts');
      writeFileSync(join(directory,'statistics.json'),JSON.stringify({pass:true,rows:data},null,2));
      const metrics=await call('Page.getLayoutMetrics');
      const shot=await call('Page.captureScreenshot',{format:'png',captureBeyondViewport:true,clip:{x:0,y:0,width:1400,height:Math.ceil(metrics.cssContentSize.height),scale:1}});
      writeFileSync(join(directory,'statistics.png'),Buffer.from(shot.data,'base64'));
    }
    writeFileSync(join(directory,'result.json'),JSON.stringify({pass:true,retention_form_saved:true,original_restored:true,registration_panel:true,image_days:original.image_days,reports_verified:verifiedReports},null,2));
    console.log('PASS GUI login, retention form save, original configuration restored, ingress panel, screenshot');
    outcome='pass';
  }catch(error){
    outcome=error.message;
    if(tracing)trace.push({event:'failure_dom',data:await evaluate('({title:document.getElementById("title")?.textContent,error:document.getElementById("error")?.textContent,appHidden:document.getElementById("app")?.hidden,nav:[...document.querySelectorAll("nav button")].filter(b=>b.hasAttribute("aria-current")).map(b=>b.textContent)})').catch(()=>null)});
    throw error;
  }finally{
    await evaluate('if(window.__osaOriginalFetch){window.fetch=window.__osaOriginalFetch;delete window.__osaOriginalFetch;delete window.__osaPaginationCalls;}').catch(()=>{});
    if(original){
      const data={enabled:original.enabled,image_days:original.image_days,event_days:original.event_days,log_days:original.log_days,audit_days:original.audit_days};
      await evaluate('fetch("/api/retention",{method:"PUT",headers:{Authorization:"Bearer "+sessionStorage.getItem("osa-token"),"Content-Type":"application/json"},body:'+JSON.stringify(JSON.stringify(data))+'}).then(r=>r.ok)').catch(()=>{});
    }
    await evaluate('sessionStorage.removeItem("osa-token")').catch(()=>{});
    if(tracing){const directory=join(__dirname,'ingress-runs','gui-navigation');mkdirSync(directory,{recursive:true});writeFileSync(join(directory,'navigation-'+Date.now()+'.json'),JSON.stringify({outcome,trace},null,2));}
    socket.close();
  }
}
main().catch(error=>{console.error(error.message);process.exitCode=1;});
