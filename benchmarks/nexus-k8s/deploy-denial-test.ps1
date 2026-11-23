param(
    [string]$NexusConfig = "$env:TEMP/osa-nexus-e2e.yaml",
    [string]$OsaConfig = "$env:TEMP/osa-cross-cluster/osa-cross.yaml"
)
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $true
if ((kubectl --kubeconfig $NexusConfig config current-context) -ne 'kind-osa-nexus-e2e') {
    throw 'This experiment requires the isolated Nexus cluster'
}
$directory = Join-Path $env:TEMP 'osa-denial-test'
New-Item -ItemType Directory -Force -Path $directory | Out-Null
$decisions = @{
    maven = @{component='org.apache.logging.log4j:log4j-core:2.14.1';reason='CVE-2021-44228';policy='TEST-deny-vulnerable';decision='TEST-MAVEN-1'}
    npm = @{component='lodash@4.17.20';reason='GHSA-35jh-r3h4-6jhm';policy='TEST-deny-vulnerable';decision='TEST-NPM-1'}
}
$data = $decisions | ConvertTo-Json -Depth 5 -Compress
Set-Content -LiteralPath (Join-Path $directory 'decisions.json') -Value $data -Encoding utf8
$record = @'
import asyncpg,asyncio,os,sys
async def main():
    c=await asyncpg.connect(os.environ['DATABASE_URL'])
    await c.execute('CREATE TABLE IF NOT EXISTS delivery_experiments(id text PRIMARY KEY, date timestamptz NOT NULL DEFAULT now(), data jsonb NOT NULL)')
    await c.execute("INSERT INTO delivery_experiments(id,data) VALUES('denial-client-20261119',$1::jsonb) ON CONFLICT(id) DO UPDATE SET data=excluded.data",sys.argv[1])
    await c.close()
    print('Test decisions recorded in PostgreSQL')
asyncio.run(main())
'@
$record | kubectl --kubeconfig $OsaConfig -n osa exec -i deploy/osa-proxy -- python - $data
kubectl --kubeconfig $NexusConfig -n osa create cm osa-denial-test --from-file=gate.py=benchmarks/nexus-k8s/denial-gateway.py --from-file=default.conf=benchmarks/nexus-k8s/denial-test.conf --from-file="decisions.json=$directory/decisions.json" --dry-run=client -o yaml | kubectl --kubeconfig $NexusConfig apply -f -

function Deploy-TestService($name, $image, $port, $command, $arguments, $mount) {
    $container = @{
        name=$name; image=$image; ports=@(@{containerPort=$port})
        readinessProbe=@{tcpSocket=@{port=$port}}
        volumeMounts=@(@{name='config';mountPath=$mount;readOnly=$true})
    }
    if ($command) { $container.command=$command; $container.args=$arguments }
    $pod = @{
        automountServiceAccountToken=$false; containers=@($container)
        volumes=@(@{name='config';configMap=@{name='osa-denial-test'}})
    }
    @{
        apiVersion='apps/v1';kind='Deployment';metadata=@{name=$name;namespace='osa'}
        spec=@{replicas=1;selector=@{matchLabels=@{app=$name}};template=@{metadata=@{labels=@{app=$name}};spec=$pod}}
    } | ConvertTo-Json -Depth 20 | kubectl --kubeconfig $NexusConfig apply -f -
    kubectl --kubeconfig $NexusConfig -n osa expose deploy $name --port=$port --target-port=$port --dry-run=client -o yaml | kubectl --kubeconfig $NexusConfig apply -f -
}
Deploy-TestService 'osa-denial-gateway' 'osa-proxy:pilot-regression' 8090 @('python') @('/test/gate.py') '/test'
Deploy-TestService 'osa-denial-nginx' 'nginx:1.28-alpine' 80 $null $null '/etc/nginx/conf.d'
kubectl --kubeconfig $NexusConfig -n osa rollout status deploy/osa-denial-gateway --timeout=90s
kubectl --kubeconfig $NexusConfig -n osa rollout status deploy/osa-denial-nginx --timeout=90s
kubectl --kubeconfig $NexusConfig -n osa exec deploy/osa-denial-nginx -- nginx -t
