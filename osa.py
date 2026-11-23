import asyncio
import hashlib
import hmac
import json
import logging
import os
import re
import signal
import tempfile
import sys
from pathlib import Path
from urllib.parse import quote
from uuid import UUID

import aiohttp
from aiohttp import web
import asyncpg
from cvss import CVSS2, CVSS3, CVSS4
from yarl import URL
from packaging.utils import parse_wheel_filename, parse_sdist_filename, canonicalize_name, InvalidWheelFilename, InvalidSdistFilename, InvalidName

import operations as ops
import trivy_cache
import image_store
import ingress
import repository_projection
from db_logging import database_logs
import durable_spool
from datetime import datetime

LOG = logging.getLogger("osa")
DOWNLOAD_SUMMARY_TTL = 30
REPOSITORY_SNAPSHOT_TTL = 30
REPOSITORY_QUERY_TIMEOUT = 45
USE_REPOSITORY_PROJECTION = os.getenv('OSA_REPOSITORY_PROJECTION','0') == '1'
ROOT = Path(__file__).resolve().parent
MAVEN = os.getenv("MAVEN_UPSTREAM", "https://repo.maven.apache.org/maven2").rstrip("/")
NPM = os.getenv("NPM_UPSTREAM", "https://registry.npmjs.org").rstrip("/")
NPM_PROXY_URL = os.getenv("NPM_PROXY_URL", "").rstrip("/")
OSV = os.getenv("OSV_ENDPOINT", "https://api.osv.dev/v1/query")
NPM_OSV = os.getenv("NPM_OSV_ENDPOINT", "https://api.osv.dev/v1/query")
PYPI_OSV = os.getenv("PYPI_OSV_ENDPOINT", "https://api.osv.dev/v1/query")
GO_OSV = os.getenv("GO_OSV_ENDPOINT", "https://api.osv.dev/v1/query")
GEM_OSV = os.getenv("GEM_OSV_ENDPOINT", "https://api.osv.dev/v1/query")
NUGET_OSV = os.getenv("NUGET_OSV_ENDPOINT", "https://api.osv.dev/v1/query")
CARGO_OSV = os.getenv("CARGO_OSV_ENDPOINT", "https://api.osv.dev/v1/query")
COMPOSER_OSV = os.getenv("COMPOSER_OSV_ENDPOINT", "https://api.osv.dev/v1/query")
OSV_BATCH = os.getenv("OSV_BATCH_ENDPOINT") or f"{OSV}batch"
OSV_PURL_TYPES = {"cargo", "composer", "gem", "golang", "maven", "npm", "nuget", "pypi"}
REGISTRY = "registry-1.docker.io"
TOKEN_SERVICE = "https://auth.docker.io/token"
DIGEST = re.compile(r"sha256:[a-f0-9]{64}")
NAME = r"[a-z0-9]+(?:(?:[._]|__|-+)[a-z0-9]+)*"
REGISTRY_PATH = re.compile(rf"/v2/(?P<name>{NAME}(?:/{NAME})*)/(?P<kind>manifests|blobs)/(?P<ref>[a-zA-Z0-9_.:-]+)")
MAVEN_SEGMENT = re.compile(r"[a-zA-Z0-9_+.-]+")
MAVEN_EXTENSIONS = (
    ".pom", ".jar", ".war", ".aar", ".ear", ".zip", ".module", ".tar.gz", ".tar.bz2", ".klib", ".hpi", ".jpi", ".nar", ".exe",
)
NPM_SEGMENT = r"[A-Za-z0-9_~][A-Za-z0-9._~-]*"
NPM_NAME = rf"(?:@{NPM_SEGMENT}/)?{NPM_SEGMENT}"
NPM_VERSION = r"(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)(?:-[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*)?(?:\+[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*)?"
NPM_METADATA = re.compile(rf"(?P<name>{NPM_NAME})(?:/(?P<version>[A-Za-z0-9_.+~-]+))?")
NPM_DIST_TAGS = re.compile(rf"-/package/(?P<name>{NPM_NAME})/dist-tags")
NPM_TARBALL = re.compile(rf"(?P<name>{NPM_NAME})/-/(?P<file>{NPM_SEGMENT}-[A-Za-z0-9.+-]+\.tgz)")
MANIFEST_LIMIT = 2 * 1024 * 1024
SEVERITIES = ("UNKNOWN", "NONE", "LOW", "MEDIUM", "HIGH", "CRITICAL")
REQUEST_HEADERS = {"accept", "range", "if-none-match", "if-modified-since", "if-range", "user-agent"}
RESPONSE_HEADERS = {
    "content-type", "content-length", "content-encoding", "content-range", "accept-ranges",
    "etag", "last-modified", "cache-control", "vary", "docker-content-digest",
    "docker-distribution-api-version", "retry-after", "ratelimit-limit", "ratelimit-remaining",
}
MAVEN_ROUTES = {"maven-central": ("/maven/", MAVEN)}
for name, upstream in json.loads(os.getenv("OSA_MAVEN_REPOSITORIES") or "{}").items():
    if (name in MAVEN_ROUTES or not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,62}", name)
            or not isinstance(upstream, str) or not URL(upstream).is_absolute()
            or URL(upstream).scheme not in {"http", "https"} or URL(upstream).user
            or URL(upstream).query or URL(upstream).fragment):
        raise ValueError("Invalid Maven repository definition")
    MAVEN_ROUTES[name] = (f"/repositories/{name}/maven/", upstream.rstrip("/"))


REPOSITORY_KINDS = {
    "maven": ("Java", "Maven / Gradle"), "npm": ("JavaScript", "npm"),
    "pypi": ("Python", "PyPI · входной Nginx/Nexus"), "image": ("Контейнеры", "Docker / OCI"),
    "go": ("Go", "Go modules · входной Nginx/Nexus"),
    "gem": ("Ruby", "RubyGems · universal .gem"),
    "nuget": (".NET", "NuGet · .nupkg"),
    "cargo": ("Rust", "Cargo .crate · raw proxy"),
    "composer": ("PHP", "Composer · approved GitHub dist"),
}
REPOSITORY_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,254}")


def repository_origin(source, kind):
    if not isinstance(source, str) or any(ord(c)<32 or ord(c)==127 for c in source):
        return None
    if kind == "image" and "://" not in source and re.fullmatch(r"[A-Za-z0-9.-]+(?::[0-9]+)?", source):
        source = "https://" + source
    try:
        url = URL(source)
        if url.scheme in {"http", "https"} and url.host:
            return str(url.origin())
    except (ValueError, TypeError):
        pass
    return None


def parse_ingress_repositories(raw):
    try:
        entries = json.loads(raw)
        if not isinstance(entries, list) or len(entries)>200:
            raise ValueError()
        for entry in entries:
            if (not isinstance(entry, dict) or not {'name','kind','source'}<=entry.keys()
                    or not entry.keys()<={'name','kind','source','path'}
                    or entry['kind'] not in REPOSITORY_KINDS
                    or not isinstance(entry['name'], str) or not REPOSITORY_NAME.fullmatch(entry['name'])
                    or not repository_origin(entry['source'], entry['kind'])):
                raise ValueError()
            path = entry.get('path')
            if path is not None and (not isinstance(path, str) or len(path)>1024
                    or not re.fullmatch(r'/[A-Za-z0-9_./~-]*', path) or any(p in ('.','..') for p in path.split('/'))):
                raise ValueError()
        return entries
    except (ValueError, TypeError, KeyError):
        raise ValueError('Некорректный OSA_INGRESS_REPOSITORIES; ожидается список name/kind/source/path') from None


INGRESS_REPOSITORIES = parse_ingress_repositories(os.getenv('OSA_INGRESS_REPOSITORIES') or '[]')


REPOSITORY_SOURCE_OBSERVATIONS_SQL = """
    WITH observations AS (
        SELECT repository,scan_id,count(*) AS downloads,max(date) AS last,
          bool_or(starts_with(reference,'/repository/' || repository || '/')) AS nexus_path,
          bool_or(starts_with(reference,'/v2/')) AS registry_path
        FROM events GROUP BY repository,scan_id
    )
    SELECT o.repository AS name,s.kind,s.source,s.subject,o.downloads,o.last,o.nexus_path,o.registry_path
    FROM observations o JOIN scans s ON s.id=o.scan_id
"""


REPOSITORY_OBSERVATIONS_SQL = repository_projection.OBSERVATIONS_SQL if USE_REPOSITORY_PROJECTION else REPOSITORY_SOURCE_OBSERVATIONS_SQL


async def prepare_repository_projection(db):
    if not USE_REPOSITORY_PROJECTION:return
    try:
        async with asyncio.timeout(210):
            async with db.acquire() as connection:
                await repository_projection.install(connection)
                if not await repository_projection.ready(connection):raise RuntimeError('Repository projection is not ready')
        LOG.info('Repository projection ready before HTTP startup')
    except Exception:
        LOG.exception('Repository projection preparation failed; HTTP startup refused')
        raise


async def repository_inventory(db, rows=None):
    if rows is None:
        rows = await db.fetch(REPOSITORY_OBSERVATIONS_SQL)
    routes = {}
    def add(name, kind, source, path, origin, count=0, last=None):
        upstream = repository_origin(source, kind)
        key = (name,kind,upstream)
        if key not in routes:
            category,subtype = REPOSITORY_KINDS[kind]
            routes[key] = {'type':category,'subtype':subtype,'kind':kind,'name':name,
                           'upstream':upstream or 'Неизвестен','downloads':0,'last':None,'paths':set(),'origins':set()}
        route = routes[key]
        route['downloads'] += count
        if last and (route['last'] is None or last>route['last']):route['last']=last
        if path:route['paths'].add(path)
        route['origins'].add(origin)
    for name,(path,source) in MAVEN_ROUTES.items():add(name,'maven',source,path,'proxy')
    add('npm-registry','npm',NPM,'/npm/','proxy')
    add('docker-hub','image','docker.io','/v2/','proxy')
    for entry in INGRESS_REPOSITORIES:
        path = entry.get('path') or ('/v2/' if entry['kind']=='image' else '/repository/'+entry['name']+'/')
        add(entry['name'],entry['kind'],entry['source'],path,'configured')
    for row in rows:
        if row['kind'] not in REPOSITORY_KINDS:continue
        path = None
        if row['registry_path'] and row['kind']=='image':path='/v2/'
        elif row['nexus_path'] and REPOSITORY_NAME.fullmatch(row['name']):path='/repository/'+row['name']+'/'
        add(row['name'],row['kind'],row['source'],path,'observed',row['downloads'],row['last'])
    output=[]
    for route in routes.values():
        route['paths']=sorted(route['paths']);route['origins']=sorted(route['origins'])
        route['path']=' · '.join(route['paths']) or None
        route['last']=route['last'].isoformat() if route['last'] else None
        output.append(route)
    return sorted(output,key=lambda r:(r['type'],r['subtype'],r['name'],r['upstream']))


async def repository_snapshot(db):
    # One consistent read produces both tables. Join scans only after millions
    # of events have been reduced to repository/scan groups.
    async with db.acquire() as conn, conn.transaction(isolation='repeatable_read',readonly=True):
        as_of = await conn.fetchval('SELECT statement_timestamp()')
        rows = await conn.fetch(REPOSITORY_OBSERVATIONS_SQL,timeout=REPOSITORY_QUERY_TIMEOUT)
    routes = await repository_inventory(db,rows)
    images = {}
    for row in rows:
        if row['kind']!='image':continue
        item=images.setdefault(row['subject'],{'subject':row['subject'],'downloads':0,'last':row['last']})
        item['downloads']+=row['downloads']
        item['last']=max(item['last'],row['last'])
    recent=sorted(images.values(),key=lambda r:(r['last'],r['subject']),reverse=True)[:200]
    return {'routes':routes,'images':[{**r,'last':r['last'].isoformat()} for r in recent],
            'counts_as_of':as_of.isoformat(),'cache_ttl_seconds':REPOSITORY_SNAPSHOT_TTL}


def maven_subject(path):
    parts = path.split("/")
    if len(parts) < 4 or any(p in (".", "..") or not MAVEN_SEGMENT.fullmatch(p) for p in parts):
        return None
    *group, artifact, version, filename = parts
    base = f"{artifact}-{version}"
    extension = next((ext for ext in MAVEN_EXTENSIONS if filename.endswith(ext)), None)
    if extension is None:
        return None
    stem = filename.removesuffix(extension)
    filename_bases = re.escape(base)
    if version.endswith("-SNAPSHOT"):
        timestamped = rf"{re.escape(base.removesuffix('SNAPSHOT'))}[0-9]{{8}}\.[0-9]{{6}}-[0-9]+"
        filename_bases = rf"(?:{filename_bases}|{timestamped})"
    if re.fullmatch(rf"{filename_bases}(?:-{MAVEN_SEGMENT.pattern})?", stem):
        return f"{'.'.join(group)}:{artifact}", version
    return None


def pypi_subject(relative):
    if any(part in ('.', '..') for part in relative.split('/')):
        return None
    filename = relative.rsplit('/', 1)[-1]
    if not filename or len(filename)>255:
        return None
    try:
        if filename.endswith('.whl'):
            name, version, _, _ = parse_wheel_filename(filename)
        elif filename.endswith(('.tar.gz', '.zip')):
            name, version = parse_sdist_filename(filename)
        else:
            return None
        return str(canonicalize_name(name, validate=True)), str(version)
    except (InvalidWheelFilename, InvalidSdistFilename, InvalidName):
        return None


def parse_composer_bindings(raw):
    try:
        entries=json.loads(raw)
        if not isinstance(entries,list) or len(entries)>2000:raise ValueError()
        bindings={}
        for entry in entries:
            if not isinstance(entry,dict) or set(entry)!={'path','package','version'}:raise ValueError()
            path,name,version=entry['path'],entry['package'],entry['version']
            if not ingress.composer_dist_path(path):raise ValueError()
            if not isinstance(name,str) or not re.fullmatch(r'[a-z0-9][a-z0-9_.-]{0,99}/[a-z0-9][a-z0-9_.-]{0,99}',name):raise ValueError()
            if not isinstance(version,str) or len(version)>128 or not re.fullmatch(NPM_VERSION,version):raise ValueError()
            if path in bindings:raise ValueError()
            bindings[path]=(name,version)
        return bindings
    except (ValueError,TypeError,KeyError):
        raise ValueError('Invalid OSA_COMPOSER_DIST_BINDINGS: expected unique approved path/package/version records') from None


COMPOSER_BINDINGS=parse_composer_bindings(os.getenv('OSA_COMPOSER_DIST_BINDINGS') or '[]')


def composer_subject(relative):
    return COMPOSER_BINDINGS.get(relative)


def cargo_subject(relative):
    if len(relative)>512:return None
    match=re.fullmatch(r'([A-Za-z][A-Za-z0-9_-]{0,63})/([^/]+)\.crate',relative)
    if not match:return None
    name,filename=match.groups();prefix=name+'-'
    if not filename.lower().startswith(prefix.lower()):return None
    version=filename[len(prefix):]
    if len(version)>128 or not re.fullmatch(NPM_VERSION,version):return None
    prerelease=version.split('+',1)[0].partition('-')[2]
    if any(p.isdigit() and len(p)>1 and p.startswith('0') for p in prerelease.split('.')):return None
    return name.lower(),version


def nuget_version(value):
    if len(value)>128 or not re.fullmatch(r'[0-9]{1,10}(?:\.[0-9]{1,10}){0,3}(?:-[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*)?(?:\+[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*)?',value):
        return None
    main,_,pre=value.split('+',1)[0].partition('-')
    numbers=[int(n) for n in main.split('.')]
    if any(n>2147483647 for n in numbers):return None
    while len(numbers)<3:numbers.append(0)
    if len(numbers)==4 and numbers[-1]==0:numbers.pop()
    return '.'.join(map(str,numbers))+('-'+pre.lower() if pre else '')


def nuget_subject(relative):
    if len(relative)>1024:return None
    # Nexus V2 Atom content links use ID/VERSION; older endpoints may use
    # package/ID/VERSION or an OData $value URL. Atom metadata alone is not content.
    legacy=re.fullmatch(r"(?:package/)?([A-Za-z0-9_][A-Za-z0-9_.-]{0,99})/([^/]{1,128})/?",relative,re.I)
    if not legacy:
        legacy=re.fullmatch(r"Packages\(Id='([A-Za-z0-9_][A-Za-z0-9_.-]{0,99})',Version='([^']{1,128})'\)/\$value",relative,re.I)
    if legacy:
        name,raw=legacy.groups();version=nuget_version(raw)
        return (name.lower(),version) if version is not None else None
    match=re.fullmatch(r'(?:v3-flatcontainer|v3/content/[0-9]{1,4})/([A-Za-z0-9_][A-Za-z0-9_.-]{0,99})/([^/]{1,128})/([^/]+\.nupkg)',relative,re.I)
    if not match:return None
    name,raw,filename=match.groups();name=name.lower()
    version=nuget_version(raw)
    if version is None or filename.lower()!=name+'.'+raw.lower()+'.nupkg':return None
    return name,version


def gem_subject(relative):
    # Conservative filename coordinates for universal gems; native suffixes need metadata.
    if len(relative)>1024 or not relative.startswith('gems/') or '/' in relative[5:]:
        return None
    filename=relative[5:]
    if not filename.endswith('.gem'):
        return None
    stem=filename[:-4]
    # A numeric release followed by a platform-like tail is ambiguous, even for
    # unknown platforms (for example foo-1.0-java-17). Do not invent name/version.
    if re.search(r'-[0-9][A-Za-z0-9.]*-[A-Za-z_][A-Za-z0-9_.-]*$',stem):
        return None
    match=re.fullmatch(r'([A-Za-z0-9][A-Za-z0-9_.-]*)-([0-9]+(?:\.[A-Za-z0-9]+)*)',stem)
    return match.groups() if match else None


def go_module_subject(relative):
    # Only module ZIP downloads are component attempts; .mod/.info/list are metadata.
    if len(relative)>1536 or relative.count('/@v/')!=1 or not relative.endswith('.zip'):
        return None
    module,version=relative[:-4].split('/@v/')
    def unescape(value):
        if re.search(r'!(?![a-z])',value) or re.search(r'[A-Z]',value):
            return None
        return re.sub(r'!([a-z])',lambda m:m[1].upper(),value)
    module,version=unescape(module),unescape(version)
    if not module or not version or len(module)>1024 or len(version)>255:
        return None
    parts=module.split('/')
    if ('.' not in parts[0] or parts[0]!=parts[0].lower()
            or not re.fullmatch(r'[a-z0-9][a-z0-9.-]*[a-z0-9]',parts[0])
            or any(not re.fullmatch(r'[A-Za-z0-9_~.-]+',p) or p in ('.','..') or p.endswith('.') for p in parts)):
        return None
    if not re.fullmatch('v'+NPM_VERSION,version):
        return None
    prerelease=version.split('+',1)[0].partition('-')[2]
    if any(p.isdigit() and len(p)>1 and p.startswith('0') for p in prerelease.split('.')):
        return None
    if '+' in version and not version.endswith('+incompatible'):
        return None
    major=int(version[1:].split('.')[0])
    suffix=re.fullmatch(r'v([0-9]+)',parts[-1])
    gopkg=re.fullmatch(r'gopkg\.in/.+\.v([0-9]+)',module)
    if suffix and (int(suffix[1])<2 or str(int(suffix[1]))!=suffix[1] or int(suffix[1])!=major):
        return None
    if gopkg and int(gopkg[1])!=major:
        return None
    if major>=2 and not suffix and not gopkg and not version.endswith('+incompatible'):
        return None
    return module,version


def npm_tarball_subject(relative):
    tarball = NPM_TARBALL.fullmatch(relative)
    if tarball:
        name = tarball["name"]
        prefix = name.rsplit("/", 1)[-1] + "-"
        filename = tarball["file"]
        version = filename.removesuffix(".tgz").removeprefix(prefix)
        if filename.startswith(prefix) and re.fullmatch(NPM_VERSION, version):
            return name, version
    return None


def npm_target(relative):
    subject = npm_tarball_subject(relative)
    if subject:
        return URL(f"{NPM}/{relative}"), subject
    if relative == "-/ping":
        return URL(f"{NPM}/{relative}"), None
    tags = NPM_DIST_TAGS.fullmatch(relative)
    if tags:
        name = quote(tags["name"], safe="@")
        return URL(f"{NPM}/-/package/{name}/dist-tags", encoded=True), None
    metadata = NPM_METADATA.fullmatch(relative)
    if metadata:
        name = quote(metadata["name"], safe="@")
        version = f"/{metadata['version']}" if metadata["version"] else ""
        if version in ("/.", "/.."):
            raise web.HTTPNotFound()
        return URL(f"{NPM}/{name}{version}", encoded=True), None
    raise web.HTTPNotFound()


async def rewrite_npm_metadata(upstream, proxy_url):
    data = bytearray()
    async for chunk in upstream.content.iter_chunked(128 * 1024):
        data.extend(chunk)
        if len(data) > 64 * 1024 * 1024:
            raise web.HTTPBadGateway(text="npm metadata exceeds the rewrite limit")
    try:
        packument = json.loads(data)
        if not isinstance(packument, dict):
            raise ValueError("Expected an npm metadata object")
    except ValueError as exc:
        raise web.HTTPBadGateway(text="Invalid npm metadata from upstream") from exc
    versions = packument.get("versions")
    records = [packument, *(versions.values() if isinstance(versions, dict) else ())]
    registry = URL(NPM)
    origin = registry.origin()
    prefix = registry.path.rstrip("/") + "/"
    raw_prefix = registry.raw_path.rstrip("/") + "/"
    for release in records:
        dist = release.get("dist") if isinstance(release, dict) else None
        if not isinstance(dist, dict) or not isinstance(dist.get("tarball"), str):
            continue
        try:
            url = URL(dist["tarball"], encoded=True)
            if url.scheme not in {"http", "https"} or not url.is_absolute() or url.user or url.origin() != origin:
                continue
            path = url.path
        except ValueError:
            continue
        relative = path.removeprefix(prefix)
        if path.startswith(prefix) and npm_tarball_subject(relative):
            if url.raw_path.startswith(raw_prefix):
                relative = url.raw_path.removeprefix(raw_prefix)
            dist["tarball"] = f"{proxy_url}/{relative}"
            if url.raw_query_string:
                dist["tarball"] += f"?{url.raw_query_string}"
    headers = {key: value for key, value in upstream.headers.items()
               if key.lower() in {"cache-control", "vary", "content-type"}}
    return web.Response(body=json.dumps(packument, ensure_ascii=False, separators=(",", ":")).encode(),
                        headers=headers)


def image_subjects(reference, body):
    try:
        manifest = json.loads(body)
    except (UnicodeError, ValueError):
        return []
    if not isinstance(manifest, dict):
        return []
    actual = "sha256:" + hashlib.sha256(body).hexdigest()
    if DIGEST.fullmatch(reference) and reference != actual:
        return []
    if isinstance(manifest.get("manifests"), list):
        digests = set()
        for entry in manifest["manifests"]:
            if not isinstance(entry, dict):
                continue
            digest, platform = entry.get("digest"), entry.get("platform")
            if not isinstance(digest, str) or not DIGEST.fullmatch(digest) or not isinstance(platform, dict):
                continue
            if all(isinstance(platform.get(key), str) and platform[key] not in ("", "unknown")
                   for key in ("os", "architecture")):
                digests.add(digest)
        return sorted(digests)
    if "config" in manifest and "layers" in manifest:
        return [actual]
    return []


class ObservationQueue(asyncio.Queue):
    def __init__(self, maxsize):
        super().__init__(maxsize=maxsize)
        self.dropped = 0
        self.write_failed = 0


class ObservationSpool:
    maxsize = 0  # Disk capacity, not an in-memory item limit.
    dropped = 0
    write_failed = 0

    def __init__(self):
        self.journal = durable_spool.Journal("events", "proxy")

    def put_nowait(self, event):
        self.journal.put_many([event])

    def qsize(self):
        total = 0
        for path in self.journal.root.glob("events-*.sqlite3"):
            journal = durable_spool.Journal("events", "reader", path)
            try:
                total += journal.count()
            finally:
                journal.close()
        return total

    async def join(self):
        while not await durable_spool.flush(self.journal, 1):
            pass


async def record_observations(queue, db):
    if isinstance(queue, ObservationSpool):
        async def deliver(rows):
            await ops.store_events(db, [r[2] for r in rows],
                                   [UUID(r[0]) for r in rows],
                                   [datetime.fromisoformat(r[1]) for r in rows])
        def failed(exc):
            queue.write_failed += 1
        await durable_spool.drain("events", queue.journal.root, deliver, failed)
        return
    while True:
        events = [await queue.get()]
        while len(events) < 2048:
            try:
                events.append(queue.get_nowait())
            except asyncio.QueueEmpty:
                break
        try:
            await asyncio.wait_for(ops.store_events(db, events), 10)
        except asyncio.CancelledError:
            raise
        except Exception:
            queue.write_failed += len(events)
            LOG.exception("Unable to persist %d observations", len(events))
        finally:
            for _ in events:
                queue.task_done()


def observe(queue, event):
    try:
        queue.put_nowait(event)
    except asyncio.QueueFull:
        queue.dropped += 1
        if queue.dropped == 1 or queue.dropped % 1000 == 0:
            LOG.error("Observation buffer full; dropped=%d", queue.dropped)


class UpstreamProxy:
    def __init__(self, session, queue):
        self.session = session
        self.queue = queue
        self.tokens = {}

    async def docker_token(self, name):
        cached = self.tokens.get(name)
        now = asyncio.get_running_loop().time()
        if cached and now < cached[0]:
            return cached[1]
        params = {"service": "registry.docker.io"}
        if name:
            params["scope"] = f"repository:{name}:pull"
        async with self.session.get(TOKEN_SERVICE, params=params) as response:
            response.raise_for_status()
            body = await response.json()
        if len(self.tokens) >= 4096:
            self.tokens.clear()
        token = body["token"]
        self.tokens[name] = (now + max(1, int(body.get("expires_in", 60)) - 20), token)
        return token

    async def handle(self, request):
        path = request.path
        match = REGISTRY_PATH.fullmatch(path)
        docker = path == "/v2/" or match is not None
        maven = next(((name, prefix, source) for name, (prefix, source) in MAVEN_ROUTES.items()
                      if path.startswith(prefix)), None)
        npm = path.startswith("/npm/")
        if not docker and not npm and maven is None:
            raise web.HTTPNotFound()
        headers = {key: value for key, value in request.headers.items() if key.lower() in REQUEST_HEADERS}
        headers["Accept-Encoding"] = "identity"
        subject = None
        manifest = False
        rewrite = False
        try:
            if docker:
                name = match["name"] if match else ""
                if name and "/" not in name:
                    name = f"library/{name}"
                headers["Authorization"] = f"Bearer {await self.docker_token(name)}"
                suffix = f"{name}/{match['kind']}/{match['ref']}" if match else ""
                target = URL(f"https://{REGISTRY}/v2/{suffix}")
                manifest = match and match["kind"] == "manifests"
            elif npm:
                repository, source, relative = "npm-registry", NPM, path.removeprefix("/npm/")
                target, subject = npm_target(relative)
                rewrite = request.method == "GET" and NPM_METADATA.fullmatch(relative) is not None
                if rewrite:
                    headers = {key: value for key, value in headers.items()
                               if key.lower() not in {"if-none-match", "if-modified-since", "range", "if-range"}}
            else:
                repository, prefix, source = maven
                relative = path.removeprefix(prefix)
                if not relative or any(not MAVEN_SEGMENT.fullmatch(p) or p in (".", "..")
                                       for p in relative.split("/")):
                    raise web.HTTPNotFound()
                target = URL(f"{source}/{relative}")
                subject = maven_subject(relative)
            if npm and request.rel_url.raw_query_string:
                target = URL(f"{target}?{request.rel_url.raw_query_string}", encoded=True)
            elif not npm:
                target = target.with_query(request.query)
            if (manifest or subject) and os.getenv("OSA_SCAN_EVERY_EVENT") == "1":
                headers = {k: v for k, v in headers.items()
                           if k.lower() not in {"if-none-match", "if-modified-since"}}
            async with self.session.request(request.method, target, headers=headers,
                                            allow_redirects=True, max_redirects=5,
                                            auto_decompress=rewrite) as upstream:
                if rewrite and upstream.status == 200:
                    result = await rewrite_npm_metadata(upstream, NPM_PROXY_URL or f"{request.scheme}://{request.host}/npm")
                    return result
                chunk = await upstream.content.read(128 * 1024)
                response = web.StreamResponse(status=upstream.status, headers={
                    key: value for key, value in upstream.headers.items() if key.lower() in RESPONSE_HEADERS
                })
                inspect = request.method == "GET" and upstream.status == 200
                capture = bytearray() if inspect and manifest else None
                def save_observations():
                    events = []
                    revalidated = (not npm and request.method == "GET" and upstream.status == 304
                                   and os.getenv("OSA_OBSERVE_MAVEN_REVALIDATION") == "1")
                    if subject and (inspect or revalidated):
                        events.append(("npm" if npm else "maven", source, *subject, repository, relative))
                    if capture:
                        try:
                            for digest in image_subjects(match["ref"], capture):
                                events.append(("image", "docker.io", name, digest, "docker-hub", match["ref"]))
                        except (KeyError, TypeError, AttributeError):
                            LOG.warning("Cannot interpret registry manifest for %s", name)
                    if events:
                        if isinstance(self.queue, ObservationSpool):
                            self.queue.journal.put_many(events)
                        else:
                            for event in events:
                                observe(self.queue, event)
                if not chunk:
                    save_observations()
                await response.prepare(request)
                while chunk:
                    if capture is not None:
                        if len(capture) + len(chunk) <= MANIFEST_LIMIT:
                            capture.extend(chunk)
                        else:
                            capture = None
                    following = await upstream.content.read(128 * 1024)
                    if not following:
                        save_observations()
                    await response.write(chunk)
                    chunk = following
                await response.write_eof()
                return response
        except (aiohttp.ClientError, asyncio.TimeoutError, durable_spool.SpoolUnavailable) as exc:
            LOG.warning("Proxy stream failed: %s", type(exc).__name__)
            if "response" in locals() and response.prepared:
                if request.transport:
                    request.transport.close()
                return response
            raise web.HTTPBadGateway(text="Upstream registry unavailable") from exc


def advisory_severity(advisory):
    scores = []
    for item in advisory.get("severity", []):
        try:
            calculator = {"CVSS_V2": CVSS2, "CVSS_V3": CVSS3, "CVSS_V4": CVSS4}[item["type"]]
            scores.append(calculator(item["score"]).scores()[0])
        except (KeyError, ValueError, ArithmeticError):
            continue
        except Exception:
            LOG.warning("Unrecognized CVSS vector in %s", advisory.get("id"))
    score = max(scores, default=None)
    if score is not None:
        if score == 0:
            return "NONE"
        for threshold, severity in [(9, "CRITICAL"), (7, "HIGH"), (4, "MEDIUM"), (0.1, "LOW")]:
            if score >= threshold:
                return severity
    severity = advisory.get("database_specific", {}).get("severity", "UNKNOWN")
    return severity if severity in SEVERITIES else "UNKNOWN"


def osv_fixed_versions(advisory, ecosystem, name):
    versions = set()
    for affected in advisory.get("affected", []):
        package = affected.get("package", {})
        package_name=package.get('name')
        same_name=(isinstance(package_name,str) and package_name.casefold()==name.casefold()) if ecosystem=='NuGet' else package_name==name
        if package.get("ecosystem") != ecosystem or not same_name:
            continue
        for interval in affected.get("ranges", []):
            if interval.get("type") not in ("SEMVER", "ECOSYSTEM"):
                continue
            for event in interval.get("events", []):
                fixed = event.get("fixed")
                if isinstance(fixed, str) and fixed:
                    versions.add(fixed)
    return ", ".join(sorted(versions))


async def scan_package(db, session, row, endpoint, ecosystem, vulnerability_feed):
    advisories = await ops.package_advisories(db, session, endpoint, ecosystem, row["subject"], row["version"])
    findings = []
    for advisory in advisories:
        identifier = advisory["id"]
        malware = identifier.startswith("MAL-")
        if not row["feeds"]["openssf" if malware else vulnerability_feed]:
            continue
        aliases = advisory.get("aliases", [])
        aliases = aliases if isinstance(aliases, list) else []
        findings.append({
            "id": identifier,
            "aliases": sorted({alias for alias in aliases if isinstance(alias, str) and alias != identifier}),
            "type": "malware" if malware else "vulnerability",
            "severity": advisory_severity(advisory),
            "component": row["subject"],
            "version": row["version"],
            "source": "OpenSSF / OSV" if malware else "OSV",
            "title": advisory.get("summary", identifier),
            "fixed": osv_fixed_versions(advisory, ecosystem, row["subject"]),
            "url": f"https://osv.dev/vulnerability/{identifier}",
        })
    return findings, package_inventory(row)


def package_inventory(row):
    kind = row["kind"]
    namespace, name = row["subject"].split(":", 1) if kind == "maven" else (
        row["subject"].rpartition("/")[0], row["subject"].rpartition("/")[2]
    )
    if kind == 'go':
        prefix=f"{quote(namespace, safe='/')}/" if namespace else ''
        return [package_record(row['subject'],row['version'],'golang',f"pkg:golang/{prefix}{quote(name,safe='')}@{quote(row['version'],safe='')}")]
    prefix = f"{quote(namespace, safe='')}/" if namespace else ""
    purl = f"pkg:{kind}/{prefix}{quote(name, safe='')}@{quote(row['version'], safe='')}"
    return [package_record(row["subject"], row["version"], kind, purl)]


async def query_osv_purls(session, purls):
    advisories_by_purl = {}
    for offset in range(0, len(purls), 100):
        queries = [{"package": {"purl": purl}} for purl in purls[offset:offset + 100]]
        tokens = {query["package"]["purl"]: set() for query in queries}
        batch_advisories = {query["package"]["purl"]: {} for query in queries}
        while queries:
            async with session.post(OSV_BATCH, json={"queries": queries}) as response:
                response.raise_for_status()
                batch = await response.json()
            results = batch.get("results") if isinstance(batch, dict) else None
            if not isinstance(results, list) or len(results) != len(queries):
                raise ValueError("Число результатов OSV не соответствует пакетному запросу")
            next_page = []
            for query, result in zip(queries, results):
                purl = query["package"]["purl"]
                for advisory in ops.osv_advisories(result):
                    batch_advisories[purl][advisory["id"]] = advisory
                token = ops.osv_page_token(result, tokens[purl])
                if token:
                    next_page.append({**query, "page_token": token})
            queries = next_page
        for purl, advisories in batch_advisories.items():
            advisories_by_purl[purl] = list(advisories.values())
    return advisories_by_purl


async def refresh_image_purl_cache(db, session):
    feeds = await ops.setting(db, "feeds")
    if not feeds.get("openssf"):
        return False, "OpenSSF отключён"
    rows = await db.fetch("""
        SELECT package FROM osv_cache WHERE endpoint=$1 AND ecosystem='PURL' AND version=''
          AND expires_at<=now() AND (refresh_after IS NULL OR refresh_after<=now())
          AND used_at>now()-interval '7 days' ORDER BY expires_at LIMIT 8
    """, OSV_BATCH)
    purls = [row['package'] for row in rows]
    if not purls:
        return False, "Нет активных просроченных PURL"
    try:
        advisories = await query_osv_purls(session, purls)
    except (aiohttp.ClientError, asyncio.TimeoutError, ValueError) as exc:
        await db.execute("""
            UPDATE osv_cache SET refresh_after=now()+interval '30 minutes'
            WHERE endpoint=$1 AND ecosystem='PURL' AND package=ANY($2::text[])
              AND version='' AND expires_at<=now()
        """, OSV_BATCH, purls)
        raise RuntimeError("Обновление PURL недоступно; прежние данные сохранены") from exc
    for purl in purls:
        await ops.cache_advisories(db, (OSV_BATCH, "PURL", purl, ""), advisories[purl])
    return True, f"Обновлено PURL: {len(purls)}"


def osv_image_purl(purl):
    if not isinstance(purl, str) or not purl.startswith('pkg:'):
        return False
    kind, separator, name = purl[4:].partition('/')
    return bool(separator and name) and kind in OSV_PURL_TYPES


def image_malware_eligibility(inventory, enabled):
    purls = [p.get('purl') for p in inventory]
    eligible = [p for p in purls if osv_image_purl(p)]
    without = sum(not isinstance(p, str) or not p for p in purls)
    return {'enabled': enabled if type(enabled) is bool else None,
            'eligible_records': len(eligible), 'eligible_unique_purls': len(set(eligible)),
            'unsupported_records': len(purls)-len(eligible)-without, 'without_purl_records': without,
            'supported_purl_types': sorted(OSV_PURL_TYPES)}


async def image_malware(session, inventory, db=None):
    # Query each PURL once, but retain every occurrence and its file evidence.
    packages = {}
    for package in inventory:
        purl = package.get("purl")
        if osv_image_purl(purl):
            packages.setdefault(purl, []).append(package)
    advisories_by_purl = {}
    if db is not None and packages:
        await db.execute("""
            DELETE FROM osv_cache WHERE endpoint=$1 AND ecosystem='PURL'
                AND used_at<now()-interval '30 days'
        """, OSV_BATCH)
        cached = await db.fetch("""
            UPDATE osv_cache SET used_at=now()
            WHERE endpoint=$1 AND ecosystem='PURL' AND package=ANY($2::text[]) AND expires_at>now()
            RETURNING package,advisories
        """, OSV_BATCH, list(packages))
        advisories_by_purl = {row["package"]: json.loads(row["advisories"]) for row in cached}
    purls = [purl for purl in packages if purl not in advisories_by_purl]
    fetched = await query_osv_purls(session, purls)
    for purl, advisories in fetched.items():
        advisories_by_purl[purl] = advisories
        if db is not None:
            await ops.cache_advisories(db, (OSV_BATCH, "PURL", purl, ""), advisories)
            await db.execute("""
                UPDATE osv_cache SET used_at=now()
                WHERE endpoint=$1 AND ecosystem='PURL' AND package=$2 AND version=''
            """, OSV_BATCH, purl)
    findings = []
    for purl, occurrences in packages.items():
        for advisory in advisories_by_purl[purl]:
            identifier = advisory["id"]
            if identifier.startswith("MAL-"):
                for package in occurrences:
                    location = {key: package[key] for key in ("target", "file_path")
                                if isinstance(package.get(key), str) and package[key]}
                    findings.append({
                        **location,
                        "id": identifier, "type": "malware", "severity": "UNKNOWN",
                        "component": package["name"], "version": package["version"],
                        "source": "OpenSSF / OSV", "url": f"https://osv.dev/vulnerability/{identifier}",
                    })
    return findings


def report_counts(findings, inventory):
    return {
        "finding_records": len(findings),
        "unique_component_advisories": len({(f['id'], f['type'], f['component'], f.get('version'), f.get('source')) for f in findings}),
        "distinct_advisory_ids": len({f['id'] for f in findings}),
        "inventory_records": len(inventory),
        "unique_components": len({p.get('purl') or (p['name'], p.get('version'), p.get('type')) for p in inventory}),
        "findings_without_target": sum(not f.get('target') for f in findings),
        "inventory_without_target": sum(not p.get('target') for p in inventory),
    }


def package_record(name, version, kind, purl):
    return {"name": name, "version": version, "type": kind, "purl": purl or None}


def trivy_package_record(package, kind, purl):
    record = package_record(package['Name'], package.get('Version'), kind, purl)
    if isinstance(purl, str) and purl.startswith('pkg:rpm/'):
        version, release, epoch = package.get('Version'), package.get('Release'), package.get('Epoch', 0)
        if isinstance(version, str) and version:
            record['base_version'] = version
            if isinstance(release, str) and release:
                record['release'] = release
                version += '-' + release
            if type(epoch) is int and epoch >= 0:
                record['epoch'] = epoch
                if epoch:
                    version = str(epoch) + ':' + version
            record['version'] = version
        if isinstance(package.get('Arch'), str) and package['Arch']:
            record['arch'] = package['Arch']
    return record


async def scan_image(row, cache_dir):
    image = f"docker.io/{row['subject']}@{row['version']}"
    vuln = row["feeds"]["trivy_vuln"]
    options = ["--scanners", "vuln", "--format", "json", "--list-all-pkgs"] if vuln else [
        "--format", "cyclonedx",
    ]
    Path(cache_dir).mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="scan-", dir=cache_dir) as tmp:
        for kind in trivy_cache.DATABASES:
            snapshot = trivy_cache.snapshot(kind)
            if snapshot:
                (Path(tmp) / kind).symlink_to(snapshot, target_is_directory=True)
            elif kind == "db" and vuln:
                raise RuntimeError("Общая база Trivy ещё не опубликована")
        process = await asyncio.create_subprocess_exec(
            "trivy", "image", "--quiet", "--cache-dir", tmp, "--image-src", "remote",
            "--skip-db-update", "--skip-java-db-update", *options, "--timeout", "15m", image,
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
        )
        try:
            output, stderr = await asyncio.wait_for(process.communicate(), 16 * 60)
        except (asyncio.TimeoutError, asyncio.CancelledError):
            if process.returncode is None:
                process.kill()
            await process.wait()
            raise
    if process.returncode != 0:
        raise RuntimeError(stderr.decode(errors="replace")[-2000:].strip() or "Trivy failed")
    report = json.loads(output)
    return normalize_trivy_report(report, vuln)


def normalize_trivy_report(report, vuln=True):
    if not vuln:
        return [], [package_record(p["name"], p.get("version"), p.get("type"), p.get("purl"))
                    for p in report.get("components", []) if p.get("type") in ("library", "application")]
    findings = []
    inventory = []
    for result in report.get("Results") or []:
        target = result.get("Target")
        location = {"target": target} if isinstance(target, str) and target else {}
        for package in result.get("Packages") or []:
            purl = (package.get("Identifier") or {}).get("PURL", "")
            file_path = package.get("FilePath")
            file_location = {"file_path": file_path} if isinstance(file_path, str) and file_path else {}
            inventory.append({**trivy_package_record(package, result.get("Type"), purl), **location, **file_location})
        for vulnerability in result.get("Vulnerabilities") or []:
            file_path = vulnerability.get("PkgPath")
            file_location = {"file_path": file_path} if isinstance(file_path, str) and file_path else {}
            findings.append({
                **location, **file_location,
                "id": vulnerability["VulnerabilityID"], "type": "vulnerability", "source": "Trivy",
                "component": vulnerability["PkgName"], "version": vulnerability.get("InstalledVersion"),
                "severity": vulnerability.get("Severity", "UNKNOWN"), "title": vulnerability.get("Title"),
                "url": vulnerability.get("PrimaryURL"), "fixed": vulnerability.get("FixedVersion"),
            })
    return findings, inventory


async def tracked(db, feeds, operation):
    try:
        result = await operation()
    except Exception:
        for name in feeds:
            await ops.track_feed(db, name, False)
        raise
    for name in feeds:
        await ops.track_feed(db, name, True)
    return result


async def analyze(db, session, row, cache_dir):
    feeds = row["feeds"]
    if row["kind"] != "image":
        endpoint, ecosystem, feed = {
            "maven": (OSV, "Maven", "osv_vuln"),
            "npm": (NPM_OSV, "npm", "osv_npm"),
            "pypi": (PYPI_OSV, "PyPI", "osv_pypi"),
            "go": (GO_OSV, "Go", "osv_go"),
            "gem": (GEM_OSV, "RubyGems", "osv_gem"),
            "nuget": (NUGET_OSV, "NuGet", "osv_nuget"),
            "cargo": (CARGO_OSV, "crates.io", "osv_cargo"),
            "composer": (COMPOSER_OSV, "Packagist", "osv_composer"),
        }[row["kind"]]
        active = [name for name in (feed, "openssf") if feeds[name]]
        if active:
            return await tracked(db, active, lambda: scan_package(db, session, row, endpoint, ecosystem, feed))
        return [], package_inventory(row)
    findings, inventory = await tracked(db, ["trivy_vuln"] if feeds["trivy_vuln"] else [],
                                        lambda: scan_image(row, cache_dir))
    if feeds["openssf"] and any(osv_image_purl(pkg.get("purl")) for pkg in inventory):
        findings.extend(await tracked(db, ["openssf"], lambda: image_malware(session, inventory, db)))
    return findings, inventory


async def work(db, session, kind, stop, slot=0):
    worker = f"{ops.INSTANCE}/{kind}-{slot + 1}"
    root = Path(os.getenv("TRIVY_CACHE_DIR", str(Path.home() / ".cache" / "trivy")))
    cache_dir = str(root if slot == 0 else root / f"slot-{slot + 1}")
    while not stop.is_set():
        try:
            if kind == "image" and not trivy_cache.snapshot("db") and (
                await ops.setting(db, "feeds")
            )["trivy_vuln"]:
                await asyncio.sleep(3)
                continue
            row = await ops.claim(db, kind, worker, evaluate_saved_policy)
            if row is None:
                await asyncio.sleep(0.5)
                continue
            lease = asyncio.create_task(ops.heartbeat_lease(db, row))
            limit = 20 * 60 if kind == "image" else 120
            LOG.info("Scan execution event=%s kind=%s subject=%s version=%s", row["event_id"], kind, row["subject"], row["version"])
            scan = asyncio.create_task(asyncio.wait_for(analyze(db, session, row, cache_dir), limit))
            try:
                await asyncio.wait({lease, scan}, return_when=asyncio.FIRST_COMPLETED)
                if lease.done():
                    lease.result()
                findings, inventory = scan.result()
                await ops.complete_event(db, row, findings, inventory, None, evaluate_saved_policy)
            except asyncio.CancelledError:
                await ops.complete_event(db, row, [], [], "Воркер остановлен")
                raise
            except Exception as exc:
                LOG.warning("Event %s attempt %s failed: %s", row["event_id"], row["attempts"], exc)
                await ops.complete_event(db, row, [], [], str(exc)[:2000] or type(exc).__name__)
            finally:
                for task in (lease, scan):
                    task.cancel()
                await asyncio.gather(lease, scan, return_exceptions=True)
        except (asyncpg.PostgresError, OSError, asyncio.TimeoutError):
            LOG.exception("Worker cannot persist scan state")
            await asyncio.sleep(3)


async def run_workers(db, session, role):
    tasks = {}
    sampler = ops.ResourceSampler()
    try:
        while True:
            desired = await ops.setting(db, "image_workers") if role == "worker" else int(role == "image-worker")
            target = {("image", slot) for slot in range(desired)}
            if role in ("worker", "maven-worker"):
                target.add(("maven", 0))
                target.add(("npm", 0))
                target.add(("pypi", 0))
                target.add(("go", 0))
                target.add(("gem", 0))
                target.add(("nuget", 0))
                target.add(("cargo", 0))
                target.add(("composer", 0))
            for key, (task, stop) in list(tasks.items()):
                if task.done():
                    task.result()
                    del tasks[key]
                elif key in target:
                    stop.clear()
                else:
                    stop.set()
            for kind, slot in target - tasks.keys():
                stop = asyncio.Event()
                tasks[kind, slot] = (asyncio.create_task(work(db, session, kind, stop, slot)), stop)
            await ops.report_health(db, role, sampler, desired)
            await asyncio.sleep(3)
    finally:
        for task, _ in tasks.values():
            task.cancel()
        await asyncio.gather(*(task for task, _ in tasks.values()), return_exceptions=True)


async def report_proxy_health(db, queue=None):
    sampler = ops.ResourceSampler()
    while True:
        try:
            status = ({"buffered": queue.qsize(), "capacity": queue.maxsize, "dropped": queue.dropped,
                       "write_failed": queue.write_failed} if queue is not None else
                      {name: trivy_cache.metadata(name) for name in trivy_cache.DATABASES})
            await ops.report_health(db, "proxy" if queue is not None else "db-updater", sampler, status=status)
            if queue is not None:
                await db.execute("DELETE FROM resource_samples WHERE date < now()-interval '5 minutes'")
        except (asyncpg.PostgresError, OSError, asyncio.TimeoutError):
            LOG.warning("Proxy health report unavailable")
        await asyncio.sleep(5)


async def refresh_feeds(db):
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=30)) as session:
        await asyncio.gather(
            ops.schedule(db, "osv-maven", 300,
                         lambda: ops.refresh_osv_cache(db, session, OSV, "Maven", "osv_vuln")),
            ops.schedule(db, "osv-npm", 300,
                         lambda: ops.refresh_osv_cache(db, session, NPM_OSV, "npm", "osv_npm")),
            ops.schedule(db, "osv-pypi", 300,
                         lambda: ops.refresh_osv_cache(db, session, PYPI_OSV, "PyPI", "osv_pypi")),
            ops.schedule(db, "osv-go", 300,
                         lambda: ops.refresh_osv_cache(db, session, GO_OSV, "Go", "osv_go")),
            ops.schedule(db, "osv-gem", 300,
                         lambda: ops.refresh_osv_cache(db, session, GEM_OSV, "RubyGems", "osv_gem")),
            ops.schedule(db, "osv-nuget", 300,
                         lambda: ops.refresh_osv_cache(db, session, NUGET_OSV, "NuGet", "osv_nuget")),
            ops.schedule(db, "osv-cargo", 300,
                         lambda: ops.refresh_osv_cache(db, session, CARGO_OSV, "crates.io", "osv_cargo")),
            ops.schedule(db, "osv-composer", 300,
                         lambda: ops.refresh_osv_cache(db, session, COMPOSER_OSV, "Packagist", "osv_composer")),
            ops.schedule(db, "osv-image-purls", 300,
                         lambda: refresh_image_purl_cache(db, session)),
        )


def policy_rules(saved):
    if isinstance(saved, list):
        return saved
    rules = []
    if saved.get("severity") in SEVERITIES[1:]:
        rules.append({"name": "Порог уязвимостей", "kind": "severity", "enabled": True,
                      "severity": saved["severity"]})
    if saved.get("malware"):
        rules.append({"name": "Известное ВПО", "kind": "malware", "enabled": True})
    return rules


def validate_policy_rules(rules):
    if not isinstance(rules, list) or len(rules) > 50:
        raise ValueError("Допускается до 50 политик")
    names = set()
    for rule in rules:
        if not isinstance(rule, dict):
            raise ValueError("Некорректная политика")
        kind, name = rule.get("kind"), rule.get("name")
        if not isinstance(name, str) or not name.strip() or name != name.strip() or len(name) > 100:
            raise ValueError("Укажите название политики до 100 символов")
        if name.casefold() in names or type(rule.get("enabled")) is not bool:
            raise ValueError("Названия политик должны быть уникальными")
        names.add(name.casefold())
        required = {"name", "kind", "enabled"}
        if kind == "severity" and rule.get("severity") in SEVERITIES[1:]:
            required.add("severity")
        elif kind == "software":
            package, version = rule.get("package"), rule.get("version")
            if (not isinstance(package, str) or not package.strip() or package != package.strip()
                    or not isinstance(version, str) or version != version.strip()
                    or len(package) > 300 or len(version) > 100):
                raise ValueError("Укажите точное имя ПО или PURL, версия может быть пустой")
            required.update(("package", "version"))
        elif kind != "malware":
            raise ValueError("Некорректный тип или порог политики")
        if set(rule) != required:
            raise ValueError("Некорректные параметры политики")


def evaluate_policies(findings, inventory, rules):
    matched = []
    finding_ids = set()
    software_count = 0
    for rule in rules:
        if not rule["enabled"]:
            continue
        kind = rule["kind"]
        if kind == "software":
            exists = any(
                (not rule["version"] or rule["version"] == pkg.get("version"))
                and rule["package"] in (pkg.get("name"), pkg.get("purl") or "",
                                        re.split(r"[@?#]", pkg.get("purl") or "", maxsplit=1)[0])
                for pkg in inventory
            )
            if exists:
                matched.append(rule["name"])
                software_count += 1
            continue
        hits = {
            index for index, finding in enumerate(findings)
            if (kind == "malware" and finding["type"] == "malware")
            or (kind == "severity" and finding["type"] == "vulnerability"
                and finding["severity"] in SEVERITIES
                and SEVERITIES.index(finding["severity"]) >= SEVERITIES.index(rule["severity"]))
        }
        if hits:
            matched.append(rule["name"])
            finding_ids.update(hits)
    return len(finding_ids) + software_count, matched


def evaluate_saved_policy(findings, inventory, rules):
    return evaluate_policies(findings, inventory, policy_rules(rules))


def admin_app(db, session, ingress_journal=None, completion_journal=None):
    token = os.environ["OSA_ADMIN_TOKEN"].encode()
    if len(token) < 32:
        raise ValueError("OSA_ADMIN_TOKEN must be at least 32 bytes")
    ingress_token = os.getenv('OSA_INGRESS_TOKEN', '').encode()
    if ingress_token and len(ingress_token) < 32:
        raise ValueError('OSA_INGRESS_TOKEN must be at least 32 bytes')

    @web.middleware
    async def authenticate(request, handler):
        if request.path.startswith("/api/"):
            expected = os.getenv("OSA_INGRESS_TOKEN", "").encode() if request.path in ("/api/downloads", "/api/downloads/complete", "/api/downloads/settings") and request.method == "POST" else token
            if not expected:
                expected = token
            provided = request.headers.get("Authorization", "")
            if not provided.startswith("Bearer ") or not hmac.compare_digest(provided[7:].encode(), expected):
                raise web.HTTPUnauthorized(headers={"WWW-Authenticate": "Bearer", "Cache-Control": "no-store"})
        response = await handler(request)
        response.headers["Cache-Control"] = "no-store"
        return response

    app = web.Application(client_max_size=65536, middlewares=[authenticate])

    async def json_body(request):
        if request.content_type != "application/json":
            raise web.HTTPUnsupportedMediaType()
        try:
            return await request.json()
        except (ValueError, UnicodeError) as exc:
            raise web.HTTPBadRequest(text="Некорректный JSON") from exc

    async def index(request):
        return web.FileResponse(ROOT / "index.html", headers={
            "X-Frame-Options": "DENY",
            "Content-Security-Policy": "default-src 'self'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; frame-ancestors 'none'",
        })

    async def dashboard(request):
        revision = await db.fetchrow("SELECT revision, rules FROM policies ORDER BY revision DESC LIMIT 1")
        rules = policy_rules(json.loads(revision["rules"]))
        totals = await db.fetch("SELECT state, count(*) AS n FROM scans GROUP BY state")
        rows = await db.fetch("""
            SELECT id, kind, source, subject, version, state, attempts, findings, inventory, error,
                   jsonb_array_length(inventory) AS packages, updated_at::text
            FROM scans ORDER BY observed_at DESC LIMIT 100
        """)
        scans = []
        for row in rows:
            item = dict(row)
            findings = json.loads(item["findings"])
            inventory = json.loads(item.pop("inventory"))
            item["violations"], item["matched_policies"] = (
                evaluate_policies(findings, inventory, rules) if item["state"] == "done" else (0, [])
            )
            item["findings"] = findings[:150]
            item["findings_total"] = len(findings)
            scans.append(item)
        return web.json_response({
            "rules": rules, "revision": revision["revision"], "scans": scans,
            "totals": {row["state"]: row["n"] for row in totals},
        }, headers={"Cache-Control": "no-store"})

    async def update_policy(request):
        if request.headers.get("X-OSA-Action") != "policy":
            raise web.HTTPUnsupportedMediaType()
        data = await json_body(request)
        if not isinstance(data, dict) or set(data) != {"rules", "revision"} or type(data["revision"]) is not int:
            raise web.HTTPBadRequest(text="Укажите список и редакцию политик")
        try:
            validate_policy_rules(data["rules"])
        except ValueError as exc:
            raise web.HTTPBadRequest(text=str(exc)) from exc
        async with db.acquire() as connection, connection.transaction():
            await connection.execute("SELECT pg_advisory_xact_lock(690318)")
            current = await connection.fetchval("SELECT max(revision) FROM policies")
            if current != data["revision"]:
                raise web.HTTPConflict(text="Политики уже изменились. Обновите страницу.")
            revision = await connection.fetchval(
                "INSERT INTO policies(rules) VALUES ($1::jsonb) RETURNING revision", json.dumps(data["rules"])
            )
        return web.json_response({"revision": revision})

    async def list_policies(request):
        row = await db.fetchrow("SELECT revision,rules FROM policies ORDER BY revision DESC LIMIT 1")
        return web.json_response({"revision": row["revision"], "rules": policy_rules(json.loads(row["rules"]))})

    async def scan_report(request):
        scan_id = int(request.match_info["id"])
        row = await db.fetchrow("""
            SELECT id,kind,subject,version,state,error,findings,inventory,feed_config,updated_at::text
            FROM scans WHERE id=$1
        """, scan_id)
        if not row:
            raise web.HTTPNotFound(text="Отчёт не найден")
        revision = await db.fetchrow("SELECT revision,rules FROM policies ORDER BY revision DESC LIMIT 1")
        report = dict(row)
        for key in ("findings", "inventory"):
            report[key] = json.loads(report[key])
        report["counts"] = report_counts(report["findings"], report["inventory"])
        configured = json.loads(report.pop("feed_config"))
        if row['kind'] == 'image':
            enabled = configured.get('openssf') if row['state'] in ('done', 'error') else None
            report['image_malware_eligibility'] = image_malware_eligibility(report['inventory'], enabled)
        primary = {"maven": "osv_vuln", "npm": "osv_npm", "pypi": "osv_pypi", "go": "osv_go", "gem": "osv_gem", "nuget": "osv_nuget", "cargo": "osv_cargo", "composer": "osv_composer", "image": "trivy_vuln"}[row["kind"]]
        report["feeds"] = [{"label": ops.FEEDS[key], "enabled": configured.get(key)}
                           for key in (primary, "openssf")] if row["state"] in ("done", "error") else []
        report["revision"] = revision["revision"]
        report["policy_history"] = [dict(item) for item in await db.fetch("""
            SELECT event_id,revision,violations,matched_policies,date::text,
                   (findings IS NOT NULL AND inventory IS NOT NULL) OR EXISTS(SELECT 1 FROM image_result_versions r WHERE r.id=policy_evaluations.image_result_id OR (policy_evaluations.image_result_id IS NULL AND r.digest=policy_evaluations.image_digest AND r.scanned_at<=policy_evaluations.date)) AS evidence_available
            FROM policy_evaluations WHERE scan_id=$1 ORDER BY id DESC LIMIT 100
        """, scan_id)]
        for item in report["policy_history"]:
            item["matched_policies"] = json.loads(item["matched_policies"])
        report["violations"], report["matched_policies"] = evaluate_policies(
            report["findings"], report["inventory"], policy_rules(json.loads(revision["rules"]))
        ) if row["state"] == "done" else (0, [])
        return web.json_response(report)

    async def policy_statistics(request):
        revision = await db.fetchrow("SELECT revision,rules FROM policies ORDER BY revision DESC LIMIT 1")
        rules = policy_rules(json.loads(revision["rules"]))
        rows = await db.fetch("""
            SELECT id, subject,version,findings,inventory FROM scans
            WHERE state='done' ORDER BY updated_at DESC,id DESC LIMIT 1000
        """)
        stats = {rule["name"]: {"name": rule["name"], "enabled": rule["enabled"], "count": 0, "reports": []}
                 for rule in rules}
        for row in rows:
            findings, inventory = json.loads(row["findings"]), json.loads(row["inventory"])
            for rule in rules:
                entry = stats[rule["name"]]
                if not evaluate_policies(findings, inventory, [rule])[0]:
                    continue
                entry["count"] += 1
                if len(entry["reports"]) < 20:
                    evidence = [{"id": f["id"], "url": f.get("url")} for f in findings
                                if f.get("url") and evaluate_policies([f], [], [rule])[0]]
                    entry["reports"].append({
                        "id": row["id"], "subject": row["subject"], "version": row["version"],
                        "evidence": evidence[:10],
                    })
        return web.json_response({"revision": revision["revision"], "sample": len(rows), "rules": list(stats.values())})

    repository_cached = None
    repository_until = 0
    repository_retry_until = 0
    repository_lock = asyncio.Lock()

    def repository_unavailable():
        return web.HTTPServiceUnavailable(text='Не удалось подготовить точный срез репозиториев; повторите запрос',headers={'Retry-After':'5','Cache-Control':'no-store'})

    async def repositories(request):
        nonlocal repository_cached,repository_until,repository_retry_until
        async with repository_lock:
            if asyncio.get_running_loop().time()<repository_retry_until:raise repository_unavailable()
            if repository_cached is None or asyncio.get_running_loop().time()>=repository_until:
                started=asyncio.get_running_loop().time()
                try:
                    async with asyncio.timeout(REPOSITORY_QUERY_TIMEOUT+5):
                        snapshot=await repository_snapshot(db)
                except TimeoutError:
                    repository_retry_until=asyncio.get_running_loop().time()+5
                    LOG.exception('Repository snapshot timed out after %.3fs',asyncio.get_running_loop().time()-started)
                    raise repository_unavailable() from None
                repository_cached=snapshot
                repository_until=asyncio.get_running_loop().time()+REPOSITORY_SNAPSHOT_TTL
            snapshot=repository_cached
        return web.json_response(snapshot)

    async def worker_data(request):
        data = await ops.workers(db)
        data["desired"] = await ops.setting(db, "image_workers")
        data["scale_error"] = False
        if ops.IN_CLUSTER:
            try:
                scale = await ops.kube_request(session, "GET", ops.SCALE_PATH)
                data["desired"] = scale["spec"]["replicas"]
            except (aiohttp.ClientError, OSError, asyncio.TimeoutError):
                data["desired"] = None
                data["scale_error"] = True
        queue = await db.fetch("SELECT phase,count(*) AS n FROM events GROUP BY phase")
        data["queue"] = {row["phase"]: row["n"] for row in queue}
        data["autoscale"] = await ops.setting(db, "image_autoscale")
        data["scaling_history"] = [dict(row) for row in await db.fetch("""
            SELECT date::text,previous,target,waiting,active FROM scaling_events ORDER BY id DESC LIMIT 20
        """)]
        return web.json_response(data)

    async def configure_autoscale(request):
        data = await json_body(request)
        if (not isinstance(data, dict) or set(data) != {"enabled", "max"}
                or type(data["enabled"]) is not bool or type(data["max"]) is not int
                or not 1 <= data["max"] <= 8):
            raise web.HTTPBadRequest(text="Укажите максимум от 1 до 8 и режим масштабирования")
        await ops.save_setting(db, "image_autoscale", data)
        return web.json_response(data)

    async def scale_workers(request):
        data = await json_body(request)
        if (await ops.setting(db, "image_autoscale"))["enabled"]:
            raise web.HTTPConflict(text="Для ручного управления выключите автомасштабирование")
        count = data.get("count") if isinstance(data, dict) else None
        if type(count) is not int or not 0 <= count <= 8:
            raise web.HTTPBadRequest(text="Количество воркеров должно быть от 0 до 8")
        if ops.IN_CLUSTER:
            try:
                await ops.kube_request(session, "PATCH", ops.SCALE_PATH, {"spec": {"replicas": count}})
            except (aiohttp.ClientError, OSError, asyncio.TimeoutError) as exc:
                raise web.HTTPServiceUnavailable(text="API масштабирования Kubernetes недоступен") from exc
        else:
            await ops.save_setting(db, "image_workers", count)
        return web.json_response({"count": count})

    async def feeds(request):
        enabled = await ops.setting(db, "feeds")
        health = await db.fetch("SELECT feed, checked_at::text, success, checks FROM feed_health")
        by_id = {row["feed"]: dict(row) for row in health}
        return web.json_response([
            {"id": name, "label": label, "enabled": enabled[name], **by_id.get(name, {})}
            for name, label in ops.FEEDS.items()
        ])

    async def feed_cache(request):
        rows = await db.fetch("""
            SELECT ecosystem,count(*) AS total,
              count(*) FILTER(WHERE expires_at>now()) AS fresh,
              count(*) FILTER(WHERE expires_at<=now()) AS expired,
              count(*) FILTER(WHERE expires_at<=now() AND refresh_after>now()) AS backoff,
              count(*) FILTER(WHERE expires_at<=now() AND used_at>now()-interval '7 days'
                AND (refresh_after IS NULL OR refresh_after<=now())) AS eligible,
              min(expires_at) FILTER(WHERE expires_at<=now())::text AS oldest_expired_at,
              min(refresh_after) FILTER(WHERE expires_at<=now() AND refresh_after>now())::text AS retry_at
            FROM osv_cache WHERE (endpoint=$1 AND ecosystem='Maven')
              OR (endpoint=$2 AND ecosystem='npm') OR (endpoint=$3 AND ecosystem='PURL') OR (endpoint=$4 AND ecosystem='PyPI')
              OR (endpoint=$5 AND ecosystem='Go')
              OR (endpoint=$6 AND ecosystem='RubyGems')
              OR (endpoint=$7 AND ecosystem='NuGet')
              OR (endpoint=$8 AND ecosystem='crates.io') OR (endpoint=$9 AND ecosystem='Packagist')
            GROUP BY ecosystem ORDER BY ecosystem
        """, OSV, NPM_OSV, OSV_BATCH, PYPI_OSV, GO_OSV, GEM_OSV, NUGET_OSV, CARGO_OSV, COMPOSER_OSV)
        return web.json_response([dict(row) for row in rows])

    async def set_feeds(request):
        data = await json_body(request)
        if (not isinstance(data, dict) or not data or not data.keys() <= ops.FEEDS.keys()
                or any(type(value) is not bool for value in data.values())):
            raise web.HTTPBadRequest(text="Некорректный набор фидов")
        value = await db.fetchval("UPDATE settings SET value=value || $1::jsonb WHERE key='feeds' RETURNING value",
                                  json.dumps(data))
        return web.json_response(json.loads(value))

    async def stats(request):
        return web.json_response(await ops.statistics(db))

    async def ranking(request):
        return web.json_response(await ops.top(db))

    async def health(request):
        try:
            data = await ops.workers(db)
            data["database"] = True
            data["history"] = await ops.resource_history(db)
        except (asyncpg.PostgresError, OSError, asyncio.TimeoutError):
            data = {"instances": [], "database": False}
        metrics = await ops.cluster_metrics(session) if ops.IN_CLUSTER else None
        data["metrics"] = metrics
        data["cluster"] = ops.IN_CLUSTER
        return web.json_response(data)

    async def event_history(request):
        rows = await db.fetch("""
            SELECT e.id, e.date::text, e.repository, e.image, e.phase, e.success, e.error,
                   e.reused, e.reference, e.scan_id, s.subject, s.version,
                   (SELECT array_agg(st.state ORDER BY st.id) FROM states st WHERE st.event_id=e.id) AS history
            FROM events e JOIN scans s ON s.id=e.scan_id ORDER BY e.id DESC LIMIT 100
        """)
        return web.json_response([dict(row) for row in rows])

    async def schedulers(request):
        rows = await db.fetch("""
            SELECT name,state,started_at::text,finished_at::text,last_success_at::text,next_at::text,detail
            FROM scheduler_status ORDER BY name
        """)
        return web.json_response([dict(row) for row in rows])

    async def image_results(request):
        rows = await db.fetch("""
            SELECT r.digest,r.scanned_at::text,r.scanner,r.result_id::text,
                (r.scanned_at+make_interval(days=>(t.value->>'image_days')::int))::text AS expires_at,
                jsonb_array_length(r.inventory) AS packages,jsonb_array_length(r.findings) AS findings,
                (SELECT id FROM scans s WHERE s.kind='image' AND s.version=r.digest AND s.state='done' ORDER BY s.updated_at DESC LIMIT 1) AS scan_id
            FROM image_results r JOIN settings t ON t.key='retention' ORDER BY r.scanned_at DESC,r.digest LIMIT 100
        """)
        return web.json_response([dict(r) for r in rows])

    async def retention(request):
        config = await ops.setting(db, "retention")
        counts = await db.fetchrow("SELECT count(*) AS images, count(*) FILTER (WHERE scanned_at<now()-make_interval(days=>$1)) AS expired FROM image_results", config["image_days"])
        return web.json_response({**config, **dict(counts)})

    async def set_retention(request):
        data = await json_body(request)
        keys = {"enabled", "image_days", "event_days", "log_days", "audit_days"}
        if (not isinstance(data, dict) or set(data) != keys or type(data["enabled"]) is not bool
                or any(type(data[k]) is not int or not 1 <= data[k] <= 3650 for k in keys - {"enabled"})):
            raise web.HTTPBadRequest(text="Срок хранения: от 1 до 3650 дней")
        await ops.save_setting(db, "retention", data)
        return web.json_response(data)

    async def clean_retention(request):
        changed, detail = await image_store.cleanup(db, manual=True)
        return web.json_response({"changed": changed, "detail": detail})

    async def register_download(request):
        if ingress_journal is None:
            raise web.HTTPServiceUnavailable(text="Ingress journal not configured")
        return await ingress.accept(request, ingress_journal, maven_subject, npm_tarball_subject, pypi_subject, go_module_subject, gem_subject, nuget_subject, cargo_subject, composer_subject)

    async def complete_download(request):
        if completion_journal is None:
            raise web.HTTPServiceUnavailable(text="Completion journal not configured")
        return await ingress.accept_completion(request, completion_journal)

    async def ingress_settings(request):
        config = await ops.setting(db, 'retention')
        return web.json_response({'log_days':config['log_days'],'enabled':config['enabled']})

    download_summary = None
    download_summary_until = 0
    download_summary_lock = asyncio.Lock()

    async def downloads(request):
        nonlocal download_summary, download_summary_until
        async with download_summary_lock:
            if download_summary is None or asyncio.get_running_loop().time() >= download_summary_until:
                counts = await db.fetchrow("SELECT count(*) AS total,count(*) FILTER (WHERE resolved) AS resolved,count(*) FILTER (WHERE error IS NOT NULL) AS errors,statement_timestamp()::text AS counts_as_of FROM download_attempts")
                download_summary = dict(counts)
                download_summary_until = asyncio.get_running_loop().time() + DOWNLOAD_SUMMARY_TTL
            counts = dict(download_summary)
        recent = await db.fetch("SELECT d.id::text,d.date::text,d.uri,d.kind,d.subject,d.version,d.response_digest,d.response_status,d.resolved,d.error, (SELECT e.scan_id FROM download_components c JOIN events e ON e.observation_id=c.observation_id WHERE c.attempt_id=d.id LIMIT 1) AS scan_id FROM download_attempts d ORDER BY d.date DESC LIMIT 30")
        return web.json_response({**counts, "counts_max_age_seconds": DOWNLOAD_SUMMARY_TTL, "recent": [dict(r) for r in recent]})

    async def unmapped_downloads(request):
        cursor=request.query.get('before')
        before_date=before_id=None
        if cursor is not None:
            try:
                if len(cursor)>200:raise ValueError()
                parts=json.loads(cursor)
                if not isinstance(parts,list) or len(parts)!=2:raise ValueError()
                before_date=datetime.fromisoformat(parts[0]);before_id=UUID(parts[1])
                if before_date.tzinfo is None:raise ValueError()
            except (ValueError,TypeError,AttributeError):
                raise web.HTTPBadRequest(text='Invalid pagination cursor') from None
        rows=await db.fetch("""SELECT d.id::text,d.date::text,d.uri,d.kind,d.repository,d.error
            FROM download_attempts d WHERE NOT d.resolved AND d.kind='composer' AND d.error=$1
              AND ($2::timestamptz IS NULL OR d.date<$2 OR (d.date=$2 AND d.id>$3::uuid))
            ORDER BY d.date DESC,d.id LIMIT 101""",ingress.COMPOSER_UNMAPPED,before_date,before_id)
        items=[dict(r) for r in rows[:100]]
        next_cursor=json.dumps([items[-1]['date'],items[-1]['id']]) if len(rows)>100 else None
        return web.json_response({'items':items,'limit':100,'has_more':len(rows)>100,'next_cursor':next_cursor},headers={'Cache-Control':'no-store'})

    app.router.add_get("/api/image-results", image_results)
    app.router.add_get("/api/retention", retention)
    app.router.add_put("/api/retention", set_retention)
    app.router.add_post("/api/retention/cleanup", clean_retention)
    app.router.add_post("/api/downloads", register_download)
    app.router.add_get("/api/downloads", downloads)
    app.router.add_get("/api/unmapped-downloads", unmapped_downloads)
    app.router.add_post("/api/downloads/complete", complete_download)
    app.router.add_post("/api/downloads/settings", ingress_settings)
    app.router.add_get("/", index)
    app.router.add_get("/api/dashboard", dashboard)
    app.router.add_put("/api/policy", update_policy)
    app.router.add_get("/api/policy", list_policies)
    app.router.add_get("/api/policy/statistics", policy_statistics)
    app.router.add_get(r"/api/reports/{id:\d{1,18}}", scan_report)
    app.router.add_get("/api/repositories", repositories)
    app.router.add_get("/api/workers", worker_data)
    app.router.add_put("/api/workers", scale_workers)
    app.router.add_put("/api/workers/autoscale", configure_autoscale)
    app.router.add_get("/api/feeds", feeds)
    app.router.add_get("/api/feeds/cache", feed_cache)
    app.router.add_put("/api/feeds", set_feeds)
    app.router.add_get("/api/statistics", stats)
    app.router.add_get("/api/top", ranking)
    app.router.add_get("/api/health", health)
    app.router.add_get("/api/events", event_history)
    async def logs(request):
        try:
            before = UUID(request.query["before"]) if "before" in request.query else None
        except ValueError as exc:
            raise web.HTTPBadRequest(text="Некорректный курсор журнала") from exc
        rows = await db.fetch("""
            SELECT id::text,date::text,instance,role,level,logger,message
            FROM service_logs
            WHERE $1::uuid IS NULL OR (date,id)<(SELECT date,id FROM service_logs WHERE id=$1)
            ORDER BY date DESC,id DESC LIMIT 200
        """, before)
        return web.json_response([dict(row) for row in rows])

    async def audit(request):
        cursor = request.query.get("before", "")
        if "before" in request.query and not re.fullmatch(r"[1-9][0-9]{0,17}", cursor):
            raise web.HTTPBadRequest(text="Некорректный курсор аудита")
        rows = await db.fetch("""
            SELECT id,date::text,entity,operation,previous,current
            FROM audit_log WHERE $1::bigint IS NULL OR id<$1 ORDER BY id DESC LIMIT 200
        """, int(cursor) if cursor else None)
        return web.json_response([{**dict(row),
                                   "previous": json.loads(row["previous"]) if row["previous"] else None,
                                   "current": json.loads(row["current"]) if row["current"] else None} for row in rows])

    app.router.add_get("/api/logs", logs)
    app.router.add_get("/api/audit", audit)
    app.router.add_get("/api/schedulers", schedulers)
    return app


async def wait_for_schema(db):
    while not await db.fetchval("""
        SELECT EXISTS (
            SELECT 1 FROM pg_attribute WHERE attrelid=to_regclass('public.osv_cache')
              AND attname='refresh_after' AND NOT attisdropped
        )
        AND to_regclass('public.policy_evaluations') IS NOT NULL
        AND to_regclass('public.service_logs') IS NOT NULL
        AND to_regclass('public.image_results') IS NOT NULL
        AND to_regclass('public.image_result_versions') IS NOT NULL
        AND EXISTS(SELECT 1 FROM pg_attribute WHERE attrelid=to_regclass('public.image_results') AND attname='result_id' AND NOT attisdropped)
        AND EXISTS(SELECT 1 FROM pg_attribute WHERE attrelid=to_regclass('public.download_attempts') AND attname='response_digest' AND NOT attisdropped)
        AND to_regclass('public.download_attempts') IS NOT NULL
        AND EXISTS (SELECT 1 FROM pg_attribute WHERE attrelid=to_regclass('public.policy_evaluations')
                    AND attname='inventory' AND NOT attisdropped)
        AND EXISTS (
            SELECT 1 FROM pg_index i
            JOIN pg_attribute a ON a.attrelid=i.indrelid
                AND a.attname='observation_id' AND NOT a.attisdropped
            WHERE i.indexrelid=to_regclass('public.events_observation_id')
                AND i.indrelid=to_regclass('public.events')
                AND i.indisunique AND i.indisvalid AND i.indisready
                AND i.indnkeyatts=1 AND a.attnum=ANY(i.indkey)
                AND i.indpred IS NULL
        )
    """):
        await asyncio.sleep(1)


@web.middleware
async def log_artifact_requests(request, handler):
    status = 500
    try:
        response = await handler(request)
        status = response.status
        return response
    except web.HTTPException as exc:
        status = exc.status
        raise
    finally:
        if request.path != "/healthz":
            LOG.info("Artifact request method=%s path=%s status=%s", request.method, request.path, status)


async def main(role):
    from db_logging import DatabaseHandler
    early = DatabaseHandler(role)
    logging.getLogger().addHandler(early)
    try:
        await run_main(role, early)
    finally:
        logging.getLogger().removeHandler(early)
        early.journal.close()


async def run_main(role, early):
    if role not in {"proxy", "worker", "maven-worker", "image-worker", "db-updater"}:
        raise ValueError(f"Unknown role {role}")
    running = asyncio.current_task()
    asyncio.get_running_loop().add_signal_handler(signal.SIGTERM, running.cancel)
    while True:
        try:
            db = await asyncpg.create_pool(os.environ["DATABASE_URL"], min_size=1, max_size=10,
                                           command_timeout=15, timeout=5)
            break
        except (OSError, asyncio.TimeoutError, asyncpg.CannotConnectNowError):
            LOG.warning("Waiting for PostgreSQL")
            await asyncio.sleep(3)
    async with db:
        if role != "proxy":
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=40)) as session:
                await wait_for_schema(db)
                async with database_logs(db, role, early):
                    if role == "db-updater":
                        await asyncio.gather(trivy_cache.updater(db), report_proxy_health(db))
                    else:
                        await run_workers(db, session, role)
            return
        async with db.acquire() as connection, connection.transaction():
            await connection.execute((ROOT / "schema.sql").read_text(encoding="utf-8"), timeout=120)
            await connection.execute("""INSERT INTO settings(key,value) VALUES('composer_dist_bindings',$1::jsonb)
                ON CONFLICT(key) DO UPDATE SET value=EXCLUDED.value WHERE settings.value IS DISTINCT FROM EXCLUDED.value""",json.dumps(COMPOSER_BINDINGS))
        await prepare_repository_projection(db)
        queue = ObservationSpool()
        ingress_journal = durable_spool.Journal("ingress", "proxy")
        completion_journal = durable_spool.Journal("completions", "proxy")
        ingress_writer = durable_spool.BatchWriter(ingress_journal)
        proxy = web.Application(middlewares=[log_artifact_requests])
        timeout = aiohttp.ClientTimeout(total=None, sock_connect=10, sock_read=90)
        async with aiohttp.ClientSession(timeout=timeout, auto_decompress=False, requote_redirect_url=False) as session, database_logs(db, role, early):
            handler = UpstreamProxy(session, queue)
            async def ready(request):
                return web.Response(text="ok")
            proxy.router.add_get("/healthz", ready)
            proxy.router.add_get("/{path:.*}", handler.handle)
            runners = [web.AppRunner(proxy, shutdown_timeout=10), web.AppRunner(admin_app(db, session, ingress_writer, completion_journal))]
            recorder = asyncio.create_task(record_observations(queue, db))
            reporter = asyncio.create_task(report_proxy_health(db, queue))
            scaler = asyncio.create_task(ops.autoscale(db, session))
            feed_refresh = asyncio.create_task(refresh_feeds(db))
            batching = asyncio.create_task(ingress_writer.run())
            intake = asyncio.create_task(ingress.record(db, ingress_journal, evaluate_saved_policy))
            cleanup = asyncio.create_task(ops.schedule(db, "retention", 300, lambda: image_store.cleanup(db)))
            completions = asyncio.create_task(ingress.record_completions(db, completion_journal, evaluate_saved_policy))
            try:
                for runner, port in zip(runners, (8080, 8081)):
                    await runner.setup()
                    await web.TCPSite(runner, "0.0.0.0", port).start()
                LOG.info("Audit proxy ready on 8080, dashboard on 8081")
                await asyncio.Event().wait()
            finally:
                for runner in runners:
                    await runner.cleanup()
                try:
                    await asyncio.wait_for(queue.join(), 4)
                except asyncio.TimeoutError:
                    LOG.warning("Shutdown retained %d observations on disk", queue.qsize())
                for task in (recorder, reporter, scaler, feed_refresh, intake, cleanup, completions, batching):
                    task.cancel()
                await asyncio.gather(recorder, reporter, scaler, feed_refresh, intake, cleanup, completions, batching, return_exceptions=True)
                queue.journal.close()
                ingress_journal.close()
                completion_journal.close()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    logging.getLogger("aiohttp.access").setLevel(logging.WARNING)
    try:
        asyncio.run(main(sys.argv[1]))
    except asyncio.CancelledError:
        pass
