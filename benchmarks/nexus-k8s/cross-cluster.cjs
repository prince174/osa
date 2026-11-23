const assert = require('node:assert/strict');
const { execFileSync } = require('node:child_process');
const { createHash } = require('node:crypto');
const { mkdtempSync, readFileSync, rmSync } = require('node:fs');
const { tmpdir } = require('node:os');
const { join } = require('node:path');

const [entry, mavenRepo = 'osa-cross-maven', npmRepo = 'osa-cross-npm'] = process.argv.slice(2);

function sha1(bytes) {
  return createHash('sha1').update(bytes).digest('hex');
}

async function download(url) {
  const response = await fetch(url, { redirect: 'error', signal: AbortSignal.timeout(50000) });
  assert.equal(response.status, 200, `GET ${url.pathname}`);
  return Buffer.from(await response.arrayBuffer());
}

async function main() {
  assert(entry, 'Usage: node cross-cluster.cjs <Nexus Nginx base URL> [maven-repo] [npm-repo]');
  assert.equal(process.platform, 'linux', 'Run this check inside the Linux CI container');
  const nexus = entry.replace(/\/+$/, '');
  const jar = new URL(
    `${nexus}/repository/${mavenRepo}/org/apache/commons/commons-lang3/3.14.0/commons-lang3-3.14.0.jar`
  );
  const jarBytes = await download(jar);
  const checksum = (await download(new URL(jar.href + '.sha1'))).toString().trim().split(/\s+/)[0];
  assert.equal(sha1(jarBytes), checksum.toLowerCase());
  console.log(JSON.stringify({ package: 'org.apache.commons:commons-lang3@3.14.0', bytes: jarBytes.length, sha1: checksum }));

  const registry = new URL(`${nexus}/repository/${npmRepo}/`);
  const packages = ['lodash@4.17.20', '@types/semver@7.5.8'];
  const distributions = new Map();
  for (const id of packages) {
    const separator = id.lastIndexOf('@');
    const name = id.slice(0, separator);
    const version = id.slice(separator + 1);
    const metadata = JSON.parse(await download(new URL(name.replace('/', '%2f'), registry)));
    const dist = metadata.versions[version].dist;
    const archiveUrl = new URL(dist.tarball);
    assert(archiveUrl.origin === registry.origin && archiveUrl.pathname.startsWith(registry.pathname),
      `Nexus returned an npm archive outside the CI route for ${id}`);
    distributions.set(id, dist);
  }
  const directory = mkdtempSync(join(tmpdir(), 'osa-cross-ci-'));
  try {
    const output = execFileSync('npm', ['pack', ...packages, '--ignore-scripts', '--json',
      '--registry=' + registry, '--pack-destination=' + directory,
      '--cache=' + join(directory, 'cache'), '--fetch-retries=0'], {
      encoding: 'utf8',
      timeout: 100000,
    });
    const archives = JSON.parse(output);
    assert.deepEqual(archives.map(({ id }) => id).sort(), packages.sort());
    for (const item of archives) {
      const bytes = readFileSync(join(directory, item.filename));
      const checksum = sha1(bytes);
      assert.equal(checksum, distributions.get(item.id).shasum);
      assert.equal(checksum, item.shasum);
      console.log(JSON.stringify({ package: item.id, bytes: bytes.length, sha1: checksum }));
    }
  } finally {
    rmSync(directory, { recursive: true, force: true });
  }
}

main().catch(error => {
  console.error(error.message);
  process.exitCode = 1;
});
