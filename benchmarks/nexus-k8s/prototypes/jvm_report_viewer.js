'use strict';
const byId=id=>document.getElementById(id);
const el=(tag,text,cls)=>{const node=document.createElement(tag);if(text!==undefined)node.textContent=String(text);if(cls)node.className=cls;return node;};
const card=title=>{const node=el('section',undefined,'card');node.append(el('h2',title));return node;};
function render(data){
  if(!data.historical_snapshot||data.freshness_checked!==false||data.usable_as_safety_decision!==false)throw Error('Неожиданный тип отчёта');
  const saved=data.snapshot,evaluation=saved.evaluation,root=byId('report');
  const warning=card(evaluation.status==='partial'?'Неполная проверка · partial':'Проверены подтверждённые координаты');warning.classList.add('warning');
  warning.append(el('p','Исторический снимок. Полнота зависимостей неизвестна; этот просмотр не подтверждает текущую безопасность компонента.'));
  root.append(warning);
  const meta=card('Доказательства');const list=el('dl');
  for(const [key,value] of [['UUID',saved.id],['Digest',saved.digest],['Версия парсера',saved.parser_revision],['Снимок записан',saved.created_at],['Источник фида',saved.feed_source]])list.append(el('dt',key),el('dd',value));meta.append(list);root.append(meta);
  if(data.download_registration){const registration=data.download_registration;list.append(el('dt','UUID загрузки Nginx'));const identity=el('dd',registration.ingress_id);identity.id='ingress-id';list.append(identity,el('dt','Путь артефакта'),el('dd',registration.path));}
  const stats=card('Результаты');const metrics=el('div',undefined,'metrics');
  for(const [value,label] of [[evaluation.evaluated_purls,'PURL проверено'],[evaluation.finding_count,'Находок в снимке'],[evaluation.unknown_archives.length,'Архивов без координат'],[evaluation.error_purls,'Ошибок проверки']]){const item=el('div',undefined,'metric');item.append(el('strong',value),el('span',label));metrics.append(item);}stats.append(metrics);root.append(stats);
  const unknown=card('Архивы без подтверждённых координат');unknown.id='unknown';const paths=el('ul');
  for(const path of evaluation.unknown_archives)paths.append(el('li',path,'path'));unknown.append(paths);root.append(unknown);
  const findings=card('Находки');const wrap=el('div',undefined,'table-wrap'),table=el('table'),head=el('tr');
  for(const title of ['ID и описание','Компонент','Тип / уровень'])head.append(el('th',title));table.append(head);
  for(const pkg of evaluation.packages)for(const finding of pkg.findings){const row=el('tr'),description=el('td'),component=el('td');
    const id=String(finding.id||'');
    if(/^[A-Za-z0-9][A-Za-z0-9._:-]{0,199}$/.test(id)){const link=el('a',id);link.href='https://osv.dev/vulnerability/'+encodeURIComponent(id);link.target='_blank';link.rel='noopener noreferrer';description.append(link);}else description.append(el('span',id));
    description.append(el('p',finding.title||id),el('p','Исправление: '+(finding.fixed||'не указано'),'muted'));
    component.append(el('code',pkg.purl),el('p',pkg.paths.join('\n'),'path'));row.append(description,component,el('td',(finding.type||'unknown')+' / '+(finding.severity||'UNKNOWN')));table.append(row);
  }wrap.append(table);findings.append(wrap);root.append(findings);
  const packages=card('Координаты и состояние проверки'),details=el('details');details.append(el('summary','Все PURL: '+evaluation.packages.length));
  const items=el('ul');for(const pkg of evaluation.packages){const item=el('li',pkg.purl+' · '+pkg.state);if(pkg.error)item.append(el('p',pkg.error));items.append(item);}details.append(items);packages.append(details);root.append(packages);
}
byId('lookup').addEventListener('submit',async event=>{
  event.preventDefault();if(byId('open').disabled)return;byId('open').disabled=true;
  byId('report').replaceChildren();byId('error').hidden=true;
  try{
    const response=await fetch('/api/jvm/reports/'+encodeURIComponent(byId('request-id').value.trim()),{headers:{Authorization:'Bearer '+byId('token').value},cache:'no-store'});
    const data=await response.json();
    if(!response.ok)throw Error(({400:'Некорректный UUID',401:'Неверный токен',404:'Снимок не найден или удалён по сроку хранения',409:'Ошибка целостности доказательств',413:'Отчёт превышает лимит выдачи'})[response.status]||'Ошибка API '+response.status);
    render(data);
  }catch(error){byId('report').replaceChildren();byId('error').textContent=error.message;byId('error').hidden=false;}
  finally{byId('open').disabled=false;}
});
