"""Static repository builder: complete catalog coverage and constrained dist rewrite."""
import copy,importlib.util,json
from pathlib import Path
spec=importlib.util.spec_from_file_location('builder',Path(__file__).with_name('build-composer-index.py'))
builder=importlib.util.module_from_spec(spec);spec.loader.exec_module(builder)
binding={'package':'symfony/process','version':'4.4.1','path':'symfony/process/legacy.zip/'+'a'*40}
snapshot={'name':'symfony/process','version':'v4.4.1','version_normalized':'4.4.1.0','require':{'php':'^7.1.3'},
    'dist':{'type':'zip','url':'https://api.github.com/repos/symfony/process/zipball/'+'a'*40,'reference':'a'*40},
    'source':{'url':'https://unwanted.invalid'},'scripts':{'post-install-cmd':'unwanted'},'repositories':[{'url':'https://unwanted.invalid'}]}
base='https://nexus.test/repository/osa-cross-composer/'
index=builder.build_index([binding],[snapshot],base)
record=index['packages']['symfony/process']['v4.4.1']
assert record['dist']['url']==base+binding['path'] and record['require']==snapshot['require']
assert not {'source','scripts','repositories'} & record.keys()
for normalized in ('99.0.0.0',{'invalid':'type'},None):
    altered=copy.deepcopy(snapshot);altered['version_normalized']=normalized
    output=builder.build_index([binding],[altered],base)
    assert output==index and 'version_normalized' not in output['packages']['symfony/process']['v4.4.1']
cases=[([binding],[],base,False),([], [snapshot],base,False),([binding],[snapshot,snapshot],base,False),
    ([{**binding,'path':binding['path'].replace('a'*40,'b'*40)}],[snapshot],base,False)]
for url in ('http://nexus.test/repository/dist/','https://user:pass@nexus.test/repository/dist/',
    base+'?token=secret',base+'#fragment','https://nexus.test/repository/../dist/','https://nexus.test/repository/%2e%2e/',
    'https://nexus.test:bad/repository/dist/','https://nexus.test/\nrepository/dist/'):
    cases.append(([binding],[snapshot],url,False))
for args in cases:
    try:builder.build_index(*args)
    except ValueError:pass
    else:raise AssertionError('Invalid metadata or dist URL accepted')
assert builder.build_index([binding],[snapshot],'http://127.0.0.1:31550/repository/osa-cross-composer/',True)
print(json.dumps({'pass':True,'negative_cases':len(cases),'catalog_coverage':True,'dist_rewritten':True,'unwanted_metadata_removed':True,'untrusted_normalized_version_ignored':True,'http_test_requires_opt_in':True}))
