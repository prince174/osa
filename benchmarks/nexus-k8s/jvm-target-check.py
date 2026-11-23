"""No-network regression for malformed prototype artifact origins."""
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).with_name('prototypes')))
from jvm_inventory_pipeline import validate_target

bad=['http://:80','http://fixture.invalid:nope','http://fixture.invalid:65536','http://fixture.invalid:0',
     'http://user:password@fixture.invalid','file://fixture.invalid','http://fixture.invalid/other']
for origin in bad:
    try:validate_target(origin,'/artifact.jar')
    except ValueError:pass
    else:raise AssertionError(origin)
for origin in ['http://fixture.invalid','https://fixture.invalid','http://fixture.invalid:31550','http://[::1]:8080']:
    validate_target(origin,'/repository/artifact.jar')
print(json.dumps({'pass':True,'invalid_origins_refused':len(bad),'valid_origins_preserved':4,'network_requests':0}))
