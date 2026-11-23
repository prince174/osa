"""Produce a reviewed binding snapshot from one explicit public Packagist release.

Does not modify Kubernetes, PostgreSQL or an existing output file.
"""
import argparse,hashlib,json,re,urllib.request
from datetime import datetime,timezone
from pathlib import Path
from composer_catalog import NAME,VERSION,merge_bindings,dependency_links

DIST=r'https://api\.github\.com/repos/([A-Za-z0-9_.-]{1,100})/([A-Za-z0-9_.-]{1,100})/zipball/([a-f0-9]{40})'

def binding_from_metadata(document,name,version):
    if not re.fullmatch(NAME,name) or not re.fullmatch(VERSION,version) or len(version)>128:raise ValueError('Expected explicit package and SemVer release')
    if not isinstance(document,dict):raise ValueError('Invalid metadata document')
    package=document.get('package',{})
    if not isinstance(package,dict) or package.get('name')!=name or not isinstance(package.get('versions'),dict):raise ValueError('Packagist package name or versions mismatch')
    candidates=[v for v in package.get('versions',{}).values() if isinstance(v,dict) and v.get('version') in (version,'v'+version)]
    if len(candidates)!=1:raise ValueError('Release missing or ambiguous')
    selected=candidates[0]
    if selected.get('name',name)!=name:raise ValueError('Version package name mismatch')
    dist=selected.get('dist',{})
    if not isinstance(dist,dict) or not isinstance(dist.get('url'),str):raise ValueError('Missing dist URL')
    match=re.fullmatch(DIST,dist.get('url',''))
    if dist.get('type')!='zip' or not match or dist.get('reference')!=match.group(3):raise ValueError('Only exact GitHub API zipball commit references supported')
    owner,repo,reference=match.groups()
    if owner in ('.','..') or repo in ('.','..'):raise ValueError('Invalid GitHub path')
    return {'path':f'{owner}/{repo}/legacy.zip/{reference}','package':name,'version':version},selected

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):raise ValueError('Metadata redirect rejected')

def release_snapshot(selected):
    return {**{k:selected[k] for k in ('name','version','version_normalized','dist') if k in selected},**dependency_links(selected)}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--package',required=True);parser.add_argument('--version',required=True)
    parser.add_argument('--base',type=Path,required=True);parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    if not re.fullmatch(NAME,args.package) or not re.fullmatch(VERSION,args.version):parser.error('Explicit package and SemVer required')
    evidence=args.output.with_suffix('.provenance.json')
    if args.output.exists() or evidence.exists():parser.error('Output exists; choose new reviewable snapshot paths')
    source='https://packagist.org/packages/'+args.package+'.json'
    with urllib.request.build_opener(NoRedirect()).open(source,timeout=30) as response:
        if response.status!=200:raise ValueError('Metadata HTTP status')
        raw=response.read(16*1024*1024+1)
    if len(raw)>16*1024*1024:raise ValueError('Metadata exceeds 16 MiB')
    binding,selected=binding_from_metadata(json.loads(raw),args.package,args.version)
    base_raw=args.base.read_bytes();merged=merge_bindings(json.loads(base_raw),binding)
    snapshot={'source':source,'fetched_at':datetime.now(timezone.utc).isoformat(),'metadata_sha256':hashlib.sha256(raw).hexdigest(),
        'base_sha256':hashlib.sha256(base_raw).hexdigest(),'binding':binding,
        'selected_metadata':release_snapshot(selected),
        'scope':'Coordinate snapshot only; no archive integrity verification, deployment or security approval'}
    with args.output.open('x',encoding='utf-8') as output:output.write(json.dumps(merged,indent=2)+'\n')
    with evidence.open('x',encoding='utf-8') as output:output.write(json.dumps(snapshot,indent=2)+'\n')
    print(json.dumps({'pass':True,'binding':binding,'records':len(merged),'output':str(args.output),'deployed':False}))

if __name__=='__main__':main()
