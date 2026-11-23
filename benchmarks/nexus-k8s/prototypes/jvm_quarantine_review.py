"""Metadata-only read-only operator routes; inherited API token middleware required."""
import base64
import binascii
from datetime import datetime
import json
from aiohttp import web
import jvm_wal_quarantine as quarantine

METADATA="wal_id,original_created,reason,payload_sha256,recorded_at,wal_acked_at,octet_length(payload) AS payload_bytes"
MAX_DETAIL_BYTES=256*1024


def metadata(row):
    return {**{key:row[key] for key in ('wal_id','original_created','reason','payload_sha256','payload_bytes')},
            'recorded_at':row['recorded_at'].isoformat(),'wal_acked_at':row['wal_acked_at'].isoformat() if row['wal_acked_at'] else None,
            'ack_state':'confirmed' if row['wal_acked_at'] else 'unknown','payload_exposed':False,'integrity_checked':False,
            'integrity_scope':'payload_and_immutable_metadata'}


def cursor(row):
    return base64.urlsafe_b64encode(json.dumps([row['recorded_at'].isoformat(),row['wal_id']],separators=(',',':')).encode()).decode().rstrip('=')


def decode(value):
    if not isinstance(value,str) or not 1<=len(value)<=4096:raise ValueError('Invalid cursor')
    raw=base64.b64decode(value+'='*((-len(value))%4),altchars=b'-_',validate=True)
    decoded=json.loads(raw)
    if not isinstance(decoded,list) or len(decoded)!=2 or not all(isinstance(item,str) for item in decoded):
        raise ValueError('Invalid cursor shape')
    stamp,identity=decoded
    stamp=datetime.fromisoformat(stamp)
    if stamp.utcoffset() is None or not isinstance(identity,str) or not 1<=len(identity)<=256 or not identity.isprintable():raise ValueError('Invalid cursor')
    return stamp,identity


def install(app,pool):
    async def listing(request):
        try:
            limit=int(request.query.get('limit','50'))
            if not 1<=limit<=100:raise ValueError('Invalid page size')
            before=decode(request.query['before']) if 'before' in request.query else None
        except (ValueError,TypeError,KeyError,binascii.Error,UnicodeError,RecursionError):
            return web.json_response({'error':'invalid_quarantine_page'},status=400)
        async with pool.acquire() as conn:
            if before:
                rows=await conn.fetch('SELECT '+METADATA+' FROM jvm_wal_quarantine_proto WHERE recorded_at<$1 OR (recorded_at=$1 AND wal_id>$2) ORDER BY recorded_at DESC,wal_id ASC LIMIT $3',*before,limit+1)
            else:
                rows=await conn.fetch('SELECT '+METADATA+' FROM jvm_wal_quarantine_proto ORDER BY recorded_at DESC,wal_id ASC LIMIT $1',limit+1)
        page=rows[:limit]
        return web.json_response({'items':[metadata(row) for row in page],'next_cursor':cursor(page[-1]) if len(rows)>limit else None,'read_only':True,'payload_exposed':False})
    async def review(request):
        identity=request.query.get('id','')
        if not 1<=len(identity)<=256 or not identity.isprintable():return web.json_response({'error':'invalid_wal_id'},status=400)
        try:
            async with pool.acquire() as conn,conn.transaction(isolation='repeatable_read',readonly=True):
                row=await conn.fetchrow('SELECT '+METADATA+' FROM jvm_wal_quarantine_proto WHERE wal_id=$1',identity)
                if row is None:
                    expired=await quarantine.tombstone(conn,identity)
                    if expired is not None:return web.json_response({'error':'quarantine_payload_expired','wal_id':identity,'payload_available':False,'purged_at':expired['purged_at'].isoformat()},status=410)
                    return web.json_response({'error':'quarantine_not_found'},status=404)
                body=metadata(row)
                if row['payload_bytes']<=MAX_DETAIL_BYTES:
                    await quarantine.load(conn,identity)
                    body['integrity_checked']=True;body['integrity_status']='verified'
                else:body['integrity_status']='not_checked_size_limit'
        except ValueError:return web.json_response({'error':'quarantine_integrity_error'},status=409)
        return web.json_response({'item':body,'read_only':True,'payload_exposed':False})
    app.router.add_get('/api/jvm/quarantine',listing)
    app.router.add_get('/api/jvm/quarantine/review',review)
