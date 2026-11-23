"""Opt-in exact repository projection installer; disabled by default."""
import hashlib,json
from pathlib import Path

TABLE="repository_event_projection"
SQL=Path(__file__).with_name("repository_projection.sql").read_text(encoding="utf-8")

KEY='repository_projection_ready'
NAMES=['repository_projection_'+part for part in ('insert','delete','update','truncate')]

def body_and_hash(sql):
    body=sql.split('\nBEGIN;\n',1)[1].rsplit('\nCOMMIT;',1)[0]
    return body,hashlib.sha256(body.encode()).hexdigest()

async def fingerprint(conn):
    columns=await conn.fetch("""SELECT attname,format_type(atttypid,atttypmod) AS type,attnotnull
       FROM pg_attribute WHERE attrelid=to_regclass('public.repository_event_projection')
       AND attnum>0 AND NOT attisdropped ORDER BY attnum""")
    expected=[('event_id','bigint'),('repository','text'),('scan_id','bigint'),('date','timestamp with time zone'),('nexus_path','boolean'),('registry_path','boolean')]
    if [(r['attname'],r['type']) for r in columns]!=expected or not all(r['attnotnull'] for r in columns):return None
    primary=await conn.fetchval("""SELECT count(*) FROM pg_constraint c JOIN pg_index i ON i.indexrelid=c.conindid
        WHERE c.conrelid=to_regclass('public.repository_event_projection') AND c.contype='p' AND c.conkey=ARRAY[1]::smallint[]
        AND NOT c.condeferrable AND c.convalidated AND i.indisvalid AND i.indisready""")
    if primary!=1:return None
    triggers=await conn.fetch("""SELECT t.tgname,t.tgtype,t.tgenabled::text AS tgenabled,t.tgoldtable,t.tgnewtable,p.proname,
       pg_get_triggerdef(t.oid) AS trigger_def,pg_get_functiondef(p.oid) AS function_def
       FROM pg_trigger t JOIN pg_proc p ON p.oid=t.tgfoid
       WHERE t.tgrelid='public.events'::regclass AND NOT t.tgisinternal AND t.tgname=ANY($1::text[])
       ORDER BY t.tgname""",NAMES)
    types={'insert':4,'delete':8,'update':16,'truncate':32}
    if len(triggers)!=4:return None
    for row in triggers:
        part=row['tgname'].removeprefix('repository_projection_')
        if row['tgtype']!=types[part] or row['tgenabled']!='O' or row['proname']!=row['tgname']:return None
        if row['tgoldtable']!=('projection_old' if part in ('delete','update') else None):return None
        if row['tgnewtable']!=('projection_new' if part in ('insert','update') else None):return None
    payload={'columns':[dict(r) for r in columns],'triggers':[dict(r) for r in triggers]}
    return hashlib.sha256(json.dumps(payload,sort_keys=True).encode()).hexdigest()

async def ready(conn,sql=SQL):
    _,digest=body_and_hash(sql)
    async with conn.transaction(isolation='repeatable_read',readonly=True):
        raw=await conn.fetchval('SELECT value FROM public.settings WHERE key=$1',KEY)
        if raw is None:return False
        marker=json.loads(raw)
        if not isinstance(marker,dict) or marker.get('version')!=1 or marker.get('sql_sha256')!=digest or marker.get('ready') is not True:return False
        actual=await fingerprint(conn)
        return actual is not None and marker.get('catalog_sha256')==actual

async def install(conn,sql=SQL,before_publish=None):
    body,digest=body_and_hash(sql)
    async with conn.transaction():
        await conn.execute("SELECT pg_advisory_xact_lock(hashtextextended('osa:repository-projection-install:v1',0))",timeout=180)
        raw=await conn.fetchval('SELECT value FROM public.settings WHERE key=$1',KEY)
        if raw is not None:
            marker=json.loads(raw);actual=await fingerprint(conn)
            if (not isinstance(marker,dict) or marker.get('version')!=1 or marker.get('sql_sha256')!=digest or
                marker.get('ready') is not True or actual is None or marker.get('catalog_sha256')!=actual):
                raise RuntimeError('Projection marker/schema differs; explicit migration required')
            return {'changed':False,'sql_sha256':digest}
        if await conn.fetchval("SELECT to_regclass('public.repository_event_projection')") is not None:
            raise RuntimeError('Unmarked existing projection requires explicit review; not rebuilt')
        await conn.execute(body,timeout=180)
        actual=await fingerprint(conn)
        if actual is None:raise RuntimeError('Projection layout did not validate')
        if before_publish is not None:await before_publish()
        marker={'version':1,'ready':True,'sql_sha256':digest,'catalog_sha256':actual}
        await conn.execute('INSERT INTO public.settings(key,value) VALUES($1,$2::jsonb)',KEY,json.dumps(marker))
    return {'changed':True,'sql_sha256':digest}


OBSERVATIONS_SQL="""WITH observations AS (
 SELECT repository,scan_id,count(*) AS downloads,max(date) AS last,
 bool_or(nexus_path) AS nexus_path,bool_or(registry_path) AS registry_path
 FROM repository_event_projection GROUP BY repository,scan_id)
 SELECT o.repository AS name,s.kind,s.source,s.subject,o.downloads,o.last,o.nexus_path,o.registry_path
 FROM observations o JOIN scans s ON s.id=o.scan_id
"""
