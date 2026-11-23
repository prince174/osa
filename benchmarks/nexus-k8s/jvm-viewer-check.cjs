const {writeFileSync,readFileSync,existsSync}=require('node:fs');
const {join}=require('node:path');
async function main(){
 const targets=await(await fetch('http://127.0.0.1:19333/json/list')).json();
 const target=targets.find(t=>t.type==='page');if(!target)throw Error('Existing CDP page unavailable');
 const socket=new WebSocket(target.webSocketDebuggerUrl);await new Promise((resolve,reject)=>{socket.onopen=resolve;socket.onerror=reject;});
 let id=0;const pending=new Map();socket.onmessage=event=>{const message=JSON.parse(event.data),job=pending.get(message.id);if(job){pending.delete(message.id);message.error?job.reject(Error(message.error.message)):job.resolve(message.result);}};
 const call=(method,params={})=>new Promise((resolve,reject)=>{const key=++id;pending.set(key,{resolve,reject});socket.send(JSON.stringify({id:key,method,params}));});
 const evaluate=async expression=>{const response=await call('Runtime.evaluate',{expression,awaitPromise:true,returnByValue:true});if(response.exceptionDetails)throw Error('Browser evaluation failed');return response.result.value;};
 const wait=async expression=>{for(let i=0;i<100;i++){if(await evaluate(expression))return;await new Promise(resolve=>setTimeout(resolve,100));}throw Error('GUI timeout: '+expression);};
 const directory=process.argv[2],original=target.url;
 const workflowPath=join(directory,'workflow.json');const findingCount=existsSync(workflowPath)?JSON.parse(readFileSync(workflowPath,'utf8')).snapshot.evaluation.finding_count:16;
 const open=async(uuid,token='test-only-jvm-viewer-'+'x'.repeat(40))=>{await evaluate(`document.getElementById('request-id').value=${JSON.stringify(uuid)};document.getElementById('token').value=${JSON.stringify(token)};document.getElementById('lookup').requestSubmit()`);await wait("!document.getElementById('open').disabled");};
 try{
  await call('Page.enable');await call('Emulation.setDeviceMetricsOverride',{width:1400,height:1100,deviceScaleFactor:1,mobile:false});
  await call('Page.navigate',{url:'http://127.0.0.1:18768/'});await wait("!!document.getElementById('lookup')");
  const identity='6f06012c-1ad9-4c7b-b5b6-27f25a055ce1';
  await open(identity,'wrong');await wait("document.getElementById('error').textContent.includes('Неверный токен')");
  if(await evaluate("document.getElementById('report').children.length"))throw Error('Stale report exposed after auth error');
  await open(identity);await wait("document.getElementById('report').textContent.includes('Неполная проверка')");
  const proof=await evaluate(`(()=>{const root=document.getElementById('report');return {historical:root.textContent.includes('Исторический снимок'),unknown:document.querySelectorAll('#unknown li').length,metrics:[...root.querySelectorAll('.metric strong')].map(n=>Number(n.textContent)),links:[...root.querySelectorAll('a')].map(a=>({href:a.href,rel:a.rel})),storage:localStorage.length+sessionStorage.length};})()`);
  if(!proof.historical||proof.unknown!==12||proof.metrics.join(',')!==`67,${findingCount},12,0`||proof.links.length!==findingCount||proof.links.some(a=>!a.href.startsWith('https://osv.dev/vulnerability/')||!a.rel.includes('noopener'))||proof.storage!==0)throw Error('Report counters/links/storage differ');
  if(existsSync(workflowPath)){const expected=JSON.parse(readFileSync(workflowPath,'utf8')).download_registration;if(expected){if(await evaluate("document.getElementById('ingress-id')?.textContent")!==expected.ingress_id)throw Error('Durable ingress link not shown');proof.durable_ingress_uuid=expected.ingress_id;}}
  const metrics=await call('Page.getLayoutMetrics');const shot=await call('Page.captureScreenshot',{format:'png',captureBeyondViewport:true,clip:{x:0,y:0,width:1400,height:Math.ceil(metrics.cssContentSize.height),scale:1}});writeFileSync(join(directory,'report.png'),Buffer.from(shot.data,'base64'));
  const headerShot=await call('Page.captureScreenshot',{format:'png'});writeFileSync(join(directory,'header.png'),Buffer.from(headerShot.data,'base64'));
  await open('bad-uuid');await wait("document.getElementById('error').textContent.includes('Некорректный UUID')");
  await open('6f06012c-1ad9-4c7b-b5b6-27f25a055ce3');await wait("document.getElementById('error').textContent.includes('Снимок не найден')");
  await open('6f06012c-1ad9-4c7b-b5b6-27f25a055ce2');await wait("document.getElementById('report').textContent.includes('<img data-xss=')");
  if(await evaluate("!!window.__jvmXss||!!document.querySelector('img[data-xss]')||[...document.querySelectorAll('#report a')].some(a=>a.href.startsWith('javascript:'))"))throw Error('Unsafe report content executed');
  writeFileSync(join(directory,'result.json'),JSON.stringify({pass:true,proof,auth_error_clears_report:true,invalid_uuid:true,unknown_uuid:true,synthetic_xss_text_only:true,safe_advisory_links:true,no_token_storage:true},null,2));
  console.log(`PASS isolated JVM viewer: historical/partial/unknown, 67 PURLs/${findingCount} findings/12 unknown, auth/errors/XSS/link checks`);
 }catch(error){writeFileSync(join(directory,'failure.json'),JSON.stringify({error:error.message,dom:await evaluate("({url:location.href,error:document.getElementById('error')?.textContent,report:document.getElementById('report')?.textContent.slice(0,1000),title:document.title})").catch(()=>null)},null,2));throw error;}
 finally{await call('Page.navigate',{url:original}).catch(()=>{});socket.close();}
}
main().catch(error=>{console.error(error.message);process.exitCode=1;});
