"""Experimental per-PURL OSV/OpenSSF evaluation using existing six-hour PG cache.

Inventory remains immutable; evaluation freshness is independent. Not a live worker.
"""
import asyncio
import aiohttp
import osa


async def evaluate(pool, session, inventory, endpoint, openssf=True, vulnerabilities=True, connection=None):
    packages = {}
    for component in inventory['components']:
        item=packages.setdefault(component['purl'], {'component':component,'paths':set()})
        item['paths'].add(component['archive_path'])
    semaphore=asyncio.Semaphore(1 if connection is not None else 4)
    async def check(purl, item):
        component=item['component']
        row={'kind':'maven','subject':component['group']+':'+component['artifact'],
             'version':component['version'],'feeds':{'openssf':openssf,'osv_vuln':vulnerabilities}}
        if not openssf and not vulnerabilities:
            return {'purl':purl,'state':'disabled','paths':sorted(item['paths']),'findings':[]}
        try:
            async with semaphore:
                if connection is not None:
                    findings,_=await osa.scan_package(connection,session,row,endpoint,'Maven','osv_vuln')
                else:
                    async with pool.acquire() as acquired:
                        findings,_=await osa.scan_package(acquired,session,row,endpoint,'Maven','osv_vuln')
            return {'purl':purl,'state':'evaluated','paths':sorted(item['paths']),'findings':findings}
        except (aiohttp.ClientError, TimeoutError, ValueError) as error:
            return {'purl':purl,'state':'error','paths':sorted(item['paths']),'findings':[],
                    'error':type(error).__name__+': '+str(error)[:500]}
    results=await asyncio.gather(*(check(purl,item) for purl,item in sorted(packages.items())))
    partial=(inventory['status']=='partial' or bool(inventory['archives_without_coordinates']) or
             any(result['state']!='evaluated' for result in results))
    return {'status':'partial' if partial else 'evaluated','dependency_completeness':'unknown',
            'feed_config':{'osv_vuln':vulnerabilities,'openssf':openssf}, 'packages':results,
            'evaluated_purls':sum(result['state']=='evaluated' for result in results),
            'error_purls':sum(result['state']=='error' for result in results),
            'unknown_archives':inventory['archives_without_coordinates'],
            'finding_count':sum(len(result['findings']) for result in results)}
