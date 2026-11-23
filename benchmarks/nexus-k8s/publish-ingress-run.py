"""Publish terminal, verified evidence into the report and standalone interactive map."""
import argparse
import html
import json
from pathlib import Path
import re
from datetime import datetime

parser = argparse.ArgumentParser()
parser.add_argument('--run',required=True)
args = parser.parse_args()
assert args.run.replace('-','').isalnum()
base = Path(__file__).resolve().parent
workspace = base.parents[1]
root = base/'ingress-runs'/args.run
result = json.loads((root/'result.json').read_text())
assert result['pass'], 'Failed runs stay archived; do not publish them as acceptance'
assert result['count']==1000000 and result['outcomes']=={'200':1000000}
point = result['timeline'][-1]
assert point['registered']==point['analyzed']==point['reused']==1000000
assert not point.get('failed',0)
assert json.loads((base/'ingress-runs/functional/tag-result.json').read_text())['pass']
assert json.loads((base/'ingress-runs/gui/result.json').read_text())['pass']
resources = [json.loads(line) for line in (root/'resources.jsonl').read_text().splitlines() if line.strip()]
wal = [json.loads(line) for line in (root/'wal-samples.jsonl').read_text().splitlines() if line.strip()]
start = datetime.fromisoformat(result['started_utc'])
ready = next(p['seconds'] for p in result['timeline'] if p['analyzed']==result['count'])
lat = result['latency_ms']
peaks = result['resource_peaks']
wal_peak = max((p.get('pending',0) for p in wal),default=0)
summary = f"1 000 000 / 1 000 000 полных OCI-загрузок; 128 одновременно; ошибок и дублей нет. 3 000 000 HTTP-запросов, {result['verified_bytes']:,} байт проверены SHA-256. p95: {lat['p95']} мс. HTTP-выдача: {result['download_seconds']} с; все решения в БД: не позднее {ready} с по выборочным замерам."
scope = 'Один небольшой digest hello-world. Все повторные попытки используют сохранённый результат; это не миллион разных образов и не миллион запусков Trivy. Новый Trivy отдельно подтверждён холодными контрольными загрузками и проверкой тега.'
text = '# Повторный миллионный прогон — приёмка\n\n'+summary+'\n\n'+scope+'\n\n'
text += f"Клиентские квитанции: [CSV gzip](client-receipts.csv.gz). [Полная сверка](result.json). Наблюдаемый максимум реальной очереди дискового WAL: {wal_peak:,} записей. Измерения периодические, мгновенные пики между ними не измерялись.\n\n"
text += '| Модуль / pod | CPU, mCPU | Рабочая RAM, MiB |\n|---|---:|---:|\n'
for name,values in peaks.items():
    text += f"| {name} | {values['cpu_mcores']} | {values['ram_mib']} |\n"
text += '\n1000 mCPU = одно ядро. Пики разных модулей не обязаны совпадать по времени; их сумма не является пиком памяти хоста.\n'
(root/'REPORT-RU.md').write_text(text,encoding='utf-8')


def plot(points, xmax=None, color='var(--blue)', label=''):
    if not points:
        return ''
    xmax = max(1,xmax or max(x for x,_ in points))
    ymax = max(1,max(y for _,y in points))
    path = ' '.join(('M' if i==0 else 'L')+f'{45+690*x/xmax:.2f},{145-120*y/ymax:.2f}' for i,(x,y) in enumerate(points))
    tips = ''.join(f'<circle cx="{45+690*x/xmax:.2f}" cy="{145-120*y/ymax:.2f}" r="5" fill="transparent"><title>{x:.1f} с: {y:.2f}</title></circle>' for x,y in points)
    return f'<svg viewBox="0 0 760 175" role="img" aria-label="{html.escape(label)}" style="width:100%;max-width:850px"><path d="M45,20 V145 H740" fill="none" stroke="var(--line)"/><path d="{path}" fill="none" stroke="{color}" stroke-width="2"/>{tips}<text x="5" y="22" fill="currentColor" font-size="12">{ymax:.0f}</text><text x="45" y="165" fill="currentColor" font-size="12">0 с</text><text x="680" y="165" fill="currentColor" font-size="12">{xmax:.0f} с</text></svg>'


parts = ['<!-- BEGIN INGRESS RESULTS --><section id="ingress-final-results" style="margin-top:24px;padding:20px;border:1px solid var(--line);border-radius:12px;background:var(--panel)">',
         '<h2>Миллионный OCI-прогон: проверенная приёмка</h2>', '<p>'+html.escape(summary)+'</p>',
         '<p class="caption">'+html.escape(scope)+'</p>',
         '<details><summary>Ход HTTP-выдачи и доставки в PostgreSQL · наведите на точки</summary>',
         '<p>Завершённые полные загрузки</p>',plot([(p['seconds'],p['completed']) for p in result['timeline']],label='Завершённые загрузки'),
         '<p>Решения сохранены в PostgreSQL</p>',plot([(p['seconds'],p['analyzed']) for p in result['timeline']],color='var(--green)',label='Готовые решения PostgreSQL'),'</details>',
         '<details><summary>Реальная очередь дискового журнала</summary>',
         plot([((datetime.fromisoformat(p['utc'])-start).total_seconds(),p['pending']) for p in wal if 'pending' in p],color='var(--orange)',label='Неподтверждённые записи WAL'),
         f'<p>Наблюдаемый максимум: {wal_peak:,}. Это прямое чтение SQLite, а не разность счётчиков HTTP и БД.</p></details>',
         '<details><summary>Динамика CPU/RAM по модулям</summary><p>Выборки Kubelet, примерно раз в 10 секунд. Значения на графиках доступны при наведении.</p>']
for name,peak in peaks.items():
    cluster,pod = name.split('/',1)
    samples = [(sample['seconds'],item) for sample in resources for item in sample.get('pods',[]) if item['cluster']==cluster and item['pod']==pod]
    parts.extend(['<details><summary>'+html.escape(name)+f" · {peak['cpu_mcores']} mCPU / {peak['ram_mib']} MiB</summary>",
                  '<p>CPU, mCPU</p>',plot([(x,p['cpu_mcores']) for x,p in samples],label='CPU '+name),
                  '<p>Рабочая RAM, MiB</p>',plot([(x,p['ram_mib']) for x,p in samples],color='var(--green)',label='RAM '+name),'</details>'])
parts += ['</details>',f'<p><a href="../benchmarks/nexus-k8s/ingress-runs/{args.run}/REPORT-RU.md">Отчёт и артефакты</a></p></section><!-- END INGRESS RESULTS -->']
page = workspace/'docs/osa-proxy-map.html'
document = page.read_text(encoding='utf-8')
block = ''.join(parts)
if '<!-- BEGIN INGRESS RESULTS -->' in document:
    document = re.sub(r'<!-- BEGIN INGRESS RESULTS -->.*?<!-- END INGRESS RESULTS -->',lambda _:block,document,flags=re.S)
else:
    document = document.replace('</main>',block+'</main>')
document = re.sub(r'(<p id="ingress-million-status">).*?(</p>)',lambda m:m[1]+html.escape(summary)+m[2],document,flags=re.S)
page.write_text(document,encoding='utf-8')
report = base/'INGRESS-DIGEST.md'
document = report.read_text(encoding='utf-8')
document = document.replace('Состояние — **выполняется**.', 'Состояние — **PASS**. '+summary+f' [Итоговый отчёт](ingress-runs/{args.run}/REPORT-RU.md).')
report.write_text(document,encoding='utf-8')
todo = workspace/'TODO.md'
document = todo.read_text(encoding='utf-8')
document = re.sub(r'- \[ \] \*\*Новый миллионный прогон\.\*\*[^\n]*',f'- [x] **Новый миллионный прогон.** 1 000 000 / 1 000 000 полных OCI pulls через Nginx и Nexus, 128 одновременно, без клиентских ошибок, потерь успешных загрузок и дублей. Все UUID, digest и состояния сверены. Повторный digest переиспользуется, Trivy только для нового результата. [Отчёт](benchmarks/nexus-k8s/ingress-runs/{args.run}/REPORT-RU.md).',document)
todo.write_text(document,encoding='utf-8')
(base/'ACTIVE-RUN.json').write_text(json.dumps({'run':args.run,'state':'complete','pass':True,'avoid_deployment_until_terminal':False,'evidence':'ingress-runs/'+args.run},indent=2))
print(json.dumps({'published':args.run,'pass':True,'wal_peak':wal_peak,'ready_seconds':ready,'p95_ms':lat['p95']},ensure_ascii=False))
