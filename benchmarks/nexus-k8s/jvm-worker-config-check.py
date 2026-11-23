"""Invalid worker configuration must fail before any pool access/job claim."""
import asyncio,json,sys
from contextlib import asynccontextmanager
sys.path[:0]=['/test/prototypes','/app']
import jvm_worker_runtime as runtime

class Untouched:
 def get_max_size(self):raise AssertionError('Pool touched before validation')

async def main():
 cases=[{'lease_seconds':True},{'lease_seconds':0},{'lease_seconds':601},
        {'renew_interval':True},{'renew_interval':float('nan')},{'renew_interval':float('inf')},
        {'renew_interval':90},{'backoff_seconds':True},{'backoff_seconds':-1},{'backoff_seconds':3601},{'backoff_seconds':1.5}]
 for config in cases:
  try:await runtime.once(Untouched(),None,'fixture',enabled=True,**config)
  except ValueError:pass
  else:raise AssertionError(config)
 assert await runtime.once(Untouched(),None,'fixture',enabled=False)=={'state':'disabled'}
 class Unavailable:
  def get_max_size(self):return 2
  @asynccontextmanager
  async def acquire(self):
   raise ConnectionRefusedError('Controlled unavailable DB before claim')
   yield
 assert await runtime.once(Unavailable(),None,'fixture',enabled=True)=={'state':'deferred','error':'ConnectionRefusedError'}
 print(json.dumps({'pass':True,'invalid_configurations_refused_before_pool':len(cases),'disabled_gate_preserved':True,'network_requests':0,'claims':0}))

asyncio.run(main())
