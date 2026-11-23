"""Invalid catalogs cannot reach kubectl; compare helper checks with real startup parser."""
import importlib.util,json,os,tempfile
from pathlib import Path
import osa
from composer_catalog import validate_catalog,merge_bindings

os.environ.setdefault('TEMP',tempfile.gettempdir())
spec=importlib.util.spec_from_file_location('deployment',Path(__file__).with_name('deploy-ingress.py'))
deployment=importlib.util.module_from_spec(spec);spec.loader.exec_module(deployment)
binding={'path':'symfony/process/legacy.zip/'+'a'*40,'package':'symfony/process','version':'4.4.1'}
valid=[[],[binding],[{**binding,'version':'1.2.3-rc.1+build.2'}],
       [{**binding,'path':'symfony/process/legacy.zip/'+format(i,'040x')} for i in range(2000)]]
invalid=[{},None,[binding,binding],[None],[{**binding,'extra':True}],
    [{**binding,'package':None}],[{**binding,'package':'Symfony/process'}],
    [{**binding,'version':True}],[{**binding,'version':'v4.4.1'}],[{**binding,'version':'dev-main'}],
    [{**binding,'version':'1.2.3-beta..1'}],[{**binding,'version':'1.2.3+'+'x'*128}],
    [{**binding,'path':[]}],[{**binding,'path':'../process/legacy.zip/'+'a'*40}],
    [{**binding,'path':'symfony/process/legacy.zip/'+'A'*40}],
    [{**binding,'path':'symfony/process/legacy.zip/'+format(i,'040x')} for i in range(2001)]]
for entries in valid+invalid:
    outcomes=[]
    for parser in (validate_catalog,lambda e:osa.parse_composer_bindings(json.dumps(e))):
        try:parser(entries);outcomes.append(True)
        except ValueError:outcomes.append(False)
    assert outcomes==([True,True] if entries in valid else [False,False]),outcomes
class ReachedCluster(Exception):pass
calls=[]
def guard(*args,**kwargs):
    calls.append(args);raise ReachedCluster()
deployment.kubectl=guard
previous=os.environ.get('OSA_TEST_COMPOSER_BINDINGS_FILE')
try:
    with tempfile.TemporaryDirectory() as directory:
        path=Path(directory)/'bindings.json';os.environ['OSA_TEST_COMPOSER_BINDINGS_FILE']=str(path)
        payloads=[json.dumps(entries).encode() for entries in invalid]+[b'{',b'\xff',b' '* (4*1024*1024+1)]
        for payload in payloads:
            path.write_bytes(payload);calls.clear()
            try:deployment.main()
            except ValueError:pass
            else:raise AssertionError('Invalid catalog accepted')
            assert not calls,'Invalid catalog reached Kubernetes'
        for entries in valid[:3]:
            path.write_text(json.dumps(entries),encoding='utf-8');calls.clear()
            try:deployment.main()
            except ReachedCluster:pass
            else:raise AssertionError('Valid catalog did not pass preflight')
            assert len(calls)==1
        path.unlink();calls.clear()
        try:deployment.main()
        except FileNotFoundError:pass
        else:raise AssertionError('Missing file accepted')
        assert not calls
finally:
    if previous is None:os.environ.pop('OSA_TEST_COMPOSER_BINDINGS_FILE',None)
    else:os.environ['OSA_TEST_COMPOSER_BINDINGS_FILE']=previous
assert merge_bindings([binding],binding)==[binding]
print(json.dumps({'pass':True,'valid_parser_cases':len(valid),'invalid_parser_cases':len(invalid),
    'invalid_file_cases_before_kubectl':len(payloads)+1,'no_cluster_mutations':True,'startup_parser_parity':True,'idempotent_merge':True}))
