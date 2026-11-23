"""Offline authority/conflict tests for the explicit Packagist snapshot importer."""
import copy,importlib.util,json
from pathlib import Path
spec=importlib.util.spec_from_file_location('composer_import',Path(__file__).with_name('import-composer-metadata.py'))
module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
name='symfony/process';version='4.4.1';ref='b'*40
release={'name':name,'version':'v'+version,'dist':{'type':'zip','url':'https://api.github.com/repos/symfony/process/zipball/'+ref,'reference':ref}}
document={'package':{'name':name,'versions':{'v'+version:release}}}
binding,selected=module.binding_from_metadata(document,name,version)
assert binding=={'package':name,'version':version,'path':'symfony/process/legacy.zip/'+ref}
assert module.merge_bindings([binding],binding)==[binding]
bad=[]
for path,value in [('package.name','other/package'),('package.versions',[]),('package.versions.v4.4.1.name','other/package'),
    ('package.versions.v4.4.1.version','dev-main'),('package.versions.v4.4.1.dist.type','tar'),
    ('package.versions.v4.4.1.dist.reference','a'*40),('package.versions.v4.4.1.dist.url','https://evil.invalid/archive.zip'),
    ('package.versions.v4.4.1.dist.url','https://api.github.com.evil.invalid/repos/symfony/process/zipball/'+ref),
    ('package.versions.v4.4.1.dist.url','https://api.github.com/repos/../process/zipball/'+ref),
    ('package.versions.v4.4.1.dist.url','https://api.github.com/repos/symfony/process/zipball/main'),
    ('package.versions.v4.4.1.dist',None)]:
    item=copy.deepcopy(document);keys=path.split('.')
    # Version keys contain dots; set the release member directly.
    if path.startswith('package.versions.v4.4.1.'):
        obj=item['package']['versions']['v4.4.1'];keys=path[len('package.versions.v4.4.1.'):].split('.')
    else:obj=item
    for key in keys[:-1]:obj=obj[key]
    obj[keys[-1]]=value;bad.append(item)
ambiguous=copy.deepcopy(document);ambiguous['package']['versions']['alias']=copy.deepcopy(release);bad.append(ambiguous)
for item in bad:
    try:module.binding_from_metadata(item,name,version)
    except ValueError:pass
    else:raise AssertionError('Untrusted or ambiguous metadata accepted')
for base in ([{**binding,'version':'9.9.9'}],[{**binding,'extra':'invalid'}],[{**binding,'path':'../process/legacy.zip/'+ref}]):
    try:module.merge_bindings(base,binding)
    except ValueError:pass
    else:raise AssertionError('Catalog conflict accepted')
try:
    import osa
except ImportError:osa=None
if osa:
    assert osa.parse_composer_bindings(json.dumps(module.merge_bindings([],binding)))=={binding['path']:(name,version)}
print(json.dumps({'pass':True,'authority_negative_cases':len(bad),'conflicts_rejected':True,'idempotent_merge':True,'service_parser_checked':osa is not None}))
