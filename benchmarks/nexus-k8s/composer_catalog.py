"""Dependency-free Composer catalog validation matching the service startup parser."""
import re

NAME=r'[a-z0-9][a-z0-9_.-]{0,99}/[a-z0-9][a-z0-9_.-]{0,99}'
VERSION=r'(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)(?:-[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*)?(?:\+[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*)?'
DEPENDENCY_FIELDS=('require','conflict','provide','replace')

def dependency_links(metadata):
    """Validate map shape/size; Composer remains the constraint grammar authority."""
    result={}
    for field in DEPENDENCY_FIELDS:
        if field not in metadata:continue
        links=metadata[field]
        if not isinstance(links,dict) or len(links)>2000:raise ValueError('Invalid dependency map: '+field)
        for name,constraint in links.items():
            if not isinstance(name,str) or len(name)>201 or not re.fullmatch(r'[a-z0-9][a-z0-9_.-]*(?:/[a-z0-9][a-z0-9_.-]*)?',name):raise ValueError('Invalid dependency name: '+field)
            if not isinstance(constraint,str) or not constraint.strip() or len(constraint)>1024 or any(ord(c)<32 for c in constraint):raise ValueError('Invalid dependency constraint: '+field)
        result[field]=dict(links)
    return result

def validate_catalog(entries):
    if not isinstance(entries,list) or len(entries)>2000:raise ValueError('Expected at most 2000 Composer bindings')
    seen=set()
    for item in entries:
        if not isinstance(item,dict) or set(item)!={'path','package','version'}:raise ValueError('Invalid binding keys')
        if not isinstance(item['package'],str) or not re.fullmatch(NAME,item['package']):raise ValueError('Invalid package')
        if not isinstance(item['version'],str) or len(item['version'])>128 or not re.fullmatch(VERSION,item['version']):raise ValueError('Invalid version')
        path=item['path']
        if not isinstance(path,str) or not re.fullmatch(r'[A-Za-z0-9_.-]{1,100}/[A-Za-z0-9_.-]{1,100}/legacy\.zip/[a-f0-9]{40}',path) or any(p in ('.','..') for p in path.split('/')):raise ValueError('Invalid path')
        if path in seen:raise ValueError('Duplicate path')
        seen.add(path)
    return entries

def merge_bindings(base,binding):
    validate_catalog(base);validate_catalog([binding])
    merged={item['path']:dict(item) for item in base}
    path=binding['path']
    if path in merged and merged[path]!=binding:raise ValueError('Conflicting binding; existing authority preserved')
    merged[path]=dict(binding)
    return validate_catalog([merged[k] for k in sorted(merged)])
