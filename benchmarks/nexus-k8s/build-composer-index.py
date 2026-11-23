"""Build a static Composer packages.json from reviewed catalog and release snapshots."""
import argparse,importlib.util,json
from pathlib import Path
from urllib.parse import urlsplit
from composer_catalog import validate_catalog,dependency_links

spec=importlib.util.spec_from_file_location('metadata_import',Path(__file__).with_name('import-composer-metadata.py'))
metadata_import=importlib.util.module_from_spec(spec);spec.loader.exec_module(metadata_import)

def build_index(bindings,snapshots,dist_base,allow_http_test=False):
    validate_catalog(bindings)
    if not isinstance(dist_base,str) or any(c.isspace() for c in dist_base) or '\\' in dist_base:raise ValueError('Invalid dist URL')
    url=urlsplit(dist_base)
    try:url.port
    except ValueError:raise ValueError('Invalid dist port') from None
    if (url.username or url.password or url.query or url.fragment or not url.hostname or
        not url.path.endswith('/') or not url.path.startswith('/repository/') or
        (url.scheme!='https' and not (allow_http_test and url.scheme=='http' and url.hostname=='127.0.0.1'))):
        raise ValueError('Explicit HTTPS Nexus dist base required; HTTP only for loopback test')
    if '%' in dist_base or any(p in ('.','..') for p in url.path.split('/')):raise ValueError('Invalid dist base path')
    by_coordinate={}
    for snapshot in snapshots:
        if not isinstance(snapshot,dict):raise ValueError('Invalid release snapshot')
        name=snapshot.get('name');version=snapshot.get('version','')
        if not isinstance(name,str):raise ValueError('Missing release name')
        if not isinstance(version,str):raise ValueError('Invalid release version')
        version=version.removeprefix('v')
        binding,_=metadata_import.binding_from_metadata({'package':{'name':name,'versions':{'release':snapshot}}},name,version)
        key=(name,version)
        if key in by_coordinate:raise ValueError('Ambiguous release snapshot')
        by_coordinate[key]=(binding,snapshot)
    packages={}
    for binding in bindings:
        key=(binding['package'],binding['version'])
        if key not in by_coordinate:raise ValueError('Catalog release lacks metadata snapshot')
        actual,snapshot=by_coordinate.pop(key)
        if actual!=binding:raise ValueError('Snapshot differs from approved binding')
        # Deliberate small allowlist: no source URLs, notify hooks or custom repositories.
        # Only the explicit catalog-bound version is authoritative. Composer derives
        # normalization itself; unvalidated upstream version_normalized is omitted.
        record={k:snapshot[k] for k in ('name','version') if k in snapshot}
        record.update(dependency_links(snapshot))
        record['name']=binding['package']
        record['dist']={'type':'zip','url':dist_base+binding['path'],'reference':snapshot['dist']['reference']}
        packages.setdefault(binding['package'],{})[snapshot['version']]=record
    if by_coordinate:raise ValueError('Unbound release snapshots supplied')
    return {'packages':packages}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--bindings',type=Path,required=True);parser.add_argument('--snapshot',type=Path,action='append',required=True)
    parser.add_argument('--dist-base',required=True);parser.add_argument('--allow-http-test',action='store_true');parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args();snapshots=[]
    for path in args.snapshot:
        data=json.loads(path.read_text(encoding='utf-8'));snapshots.append(data.get('selected_metadata',data))
    document=build_index(json.loads(args.bindings.read_text(encoding='utf-8')),snapshots,args.dist_base,args.allow_http_test)
    with args.output.open('x',encoding='utf-8') as output:output.write(json.dumps(document,indent=2)+'\n')
    print(json.dumps({'pass':True,'packages':len(document['packages']),'versions':sum(len(v) for v in document['packages'].values()),'deployed':False}))

if __name__=='__main__':main()
