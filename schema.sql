SELECT pg_advisory_xact_lock(690317);

CREATE TABLE IF NOT EXISTS service_logs (
    id uuid PRIMARY KEY,
    date timestamptz NOT NULL,
    instance text NOT NULL,
    role text NOT NULL,
    level text NOT NULL,
    logger text NOT NULL,
    message text NOT NULL
);
CREATE INDEX IF NOT EXISTS service_logs_date ON service_logs(date);
CREATE INDEX IF NOT EXISTS service_logs_page ON service_logs(date DESC,id DESC);

CREATE TABLE IF NOT EXISTS audit_log (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    date timestamptz NOT NULL DEFAULT clock_timestamp(),
    entity text NOT NULL,
    operation text NOT NULL,
    previous jsonb,
    current jsonb
);
CREATE INDEX IF NOT EXISTS audit_log_date ON audit_log(date);

CREATE TABLE IF NOT EXISTS scans (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    kind text NOT NULL CHECK (kind IN ('maven','image','npm')),
    source text NOT NULL,
    subject text NOT NULL,
    version text NOT NULL,
    observed_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    available_at timestamptz NOT NULL DEFAULT now(),
    state text NOT NULL DEFAULT 'queued' CHECK (state IN ('queued','running','done','error')),
    attempts integer NOT NULL DEFAULT 0,
    findings jsonb NOT NULL DEFAULT '[]',
    inventory jsonb NOT NULL DEFAULT '[]',
    error text,
    UNIQUE(kind, source, subject, version)
);
CREATE INDEX IF NOT EXISTS scans_queue ON scans (kind, state, available_at);
ALTER TABLE scans ADD COLUMN IF NOT EXISTS feed_config jsonb NOT NULL
    DEFAULT '{"osv_vuln":true,"trivy_vuln":true,"openssf":true}';
CREATE TABLE IF NOT EXISTS policies (
    revision bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    rules jsonb NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS policy_evaluations (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    date timestamptz NOT NULL DEFAULT clock_timestamp(),
    event_id bigint NOT NULL,
    scan_id bigint NOT NULL REFERENCES scans(id),
    revision bigint NOT NULL REFERENCES policies(revision),
    violations integer NOT NULL,
    matched_policies jsonb NOT NULL,
    UNIQUE(event_id,revision)
);
CREATE INDEX IF NOT EXISTS policy_evaluations_scan ON policy_evaluations(scan_id,id DESC);
ALTER TABLE policy_evaluations ADD COLUMN IF NOT EXISTS findings jsonb;
ALTER TABLE policy_evaluations ADD COLUMN IF NOT EXISTS inventory jsonb;
INSERT INTO policies (rules)
SELECT '{"malware":true,"severity":"HIGH"}'
WHERE NOT EXISTS (SELECT 1 FROM policies);

CREATE TABLE IF NOT EXISTS settings (
    key text PRIMARY KEY,
    value jsonb NOT NULL
);
INSERT INTO settings VALUES
    ('image_workers','1'),
    ('image_autoscale','{"enabled":false,"max":4}'),
    ('feeds','{"osv_vuln":true,"trivy_vuln":true,"openssf":true}')
ON CONFLICT DO NOTHING;

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM settings WHERE key='npm_migration') THEN
        ALTER TABLE scans DROP CONSTRAINT scans_kind_check;
        ALTER TABLE scans ADD CONSTRAINT scans_kind_check CHECK (kind IN ('maven','image','npm'));
        UPDATE settings SET value=value || '{"osv_npm":true}'::jsonb WHERE key='feeds' AND NOT value ? 'osv_npm';
        INSERT INTO settings VALUES ('npm_migration','true');
    END IF;
END $$;

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM settings WHERE key='pypi_migration') THEN
        ALTER TABLE scans DROP CONSTRAINT scans_kind_check;
        ALTER TABLE scans ADD CONSTRAINT scans_kind_check CHECK (kind IN ('maven','image','npm','pypi'));
        UPDATE settings SET value=value || '{"osv_pypi":true}'::jsonb WHERE key='feeds' AND NOT value ? 'osv_pypi';
        INSERT INTO settings VALUES ('pypi_migration','true');
    END IF;
END $$;

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM settings WHERE key='go_migration') THEN
        ALTER TABLE scans DROP CONSTRAINT scans_kind_check;
        ALTER TABLE scans ADD CONSTRAINT scans_kind_check CHECK (kind IN ('maven','image','npm','pypi','go'));
        UPDATE settings SET value=value || '{"osv_go":true}'::jsonb WHERE key='feeds' AND NOT value ? 'osv_go';
        INSERT INTO settings VALUES ('go_migration','true');
    END IF;
END $$;

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM settings WHERE key='gem_migration') THEN
        ALTER TABLE scans DROP CONSTRAINT scans_kind_check;
        ALTER TABLE scans ADD CONSTRAINT scans_kind_check CHECK (kind IN ('maven','image','npm','pypi','go','gem'));
        UPDATE settings SET value=value || '{"osv_gem":true}'::jsonb WHERE key='feeds' AND NOT value ? 'osv_gem';
        INSERT INTO settings VALUES ('gem_migration','true');
    END IF;
END $$;

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM settings WHERE key='nuget_migration') THEN
        ALTER TABLE scans DROP CONSTRAINT scans_kind_check;
        ALTER TABLE scans ADD CONSTRAINT scans_kind_check CHECK (kind IN ('maven','image','npm','pypi','go','gem','nuget'));
        UPDATE settings SET value=value || '{"osv_nuget":true}'::jsonb WHERE key='feeds' AND NOT value ? 'osv_nuget';
        INSERT INTO settings VALUES ('nuget_migration','true');
    END IF;
END $$;

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM settings WHERE key='cargo_migration') THEN
        ALTER TABLE scans DROP CONSTRAINT scans_kind_check;
        ALTER TABLE scans ADD CONSTRAINT scans_kind_check CHECK (kind IN ('maven','image','npm','pypi','go','gem','nuget','cargo'));
        UPDATE settings SET value=value || '{"osv_cargo":true}'::jsonb WHERE key='feeds' AND NOT value ? 'osv_cargo';
        INSERT INTO settings VALUES ('cargo_migration','true');
    END IF;
END $$;

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM settings WHERE key='composer_migration') THEN
        ALTER TABLE scans DROP CONSTRAINT scans_kind_check;
        ALTER TABLE scans ADD CONSTRAINT scans_kind_check CHECK (kind IN ('maven','image','npm','pypi','go','gem','nuget','cargo','composer'));
        UPDATE settings SET value=value || '{"osv_composer":true}'::jsonb WHERE key='feeds' AND NOT value ? 'osv_composer';
        INSERT INTO settings VALUES ('composer_migration','true');
    END IF;
END $$;

CREATE OR REPLACE FUNCTION osa_audit_change() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    INSERT INTO audit_log(entity,operation,previous,current)
    VALUES (TG_TABLE_NAME,TG_OP,
        CASE WHEN TG_OP <> 'INSERT' THEN to_jsonb(OLD) END,
        CASE WHEN TG_OP <> 'DELETE' THEN to_jsonb(NEW) END);
    RETURN NULL;
END $$;

CREATE TABLE IF NOT EXISTS events (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    scan_id bigint NOT NULL REFERENCES scans(id),
    date timestamptz NOT NULL DEFAULT now(),
    repository text NOT NULL,
    image text,
    reference text NOT NULL,
    phase text NOT NULL DEFAULT 'stored' CHECK (phase IN ('stored','processing','done')),
    attempts integer NOT NULL DEFAULT 0,
    lease_until timestamptz NOT NULL DEFAULT now(),
    worker text,
    success boolean,
    reused boolean NOT NULL DEFAULT false,
    error text
);
CREATE INDEX IF NOT EXISTS events_claim ON events (phase, lease_until, id) WHERE phase <> 'done';
CREATE INDEX IF NOT EXISTS events_repository ON events (repository, date DESC);
CREATE INDEX IF NOT EXISTS events_scan ON events (scan_id);

CREATE TABLE IF NOT EXISTS states (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    event_id bigint NOT NULL REFERENCES events(id),
    date timestamptz NOT NULL DEFAULT now(),
    state text NOT NULL CHECK (state IN ('stored','processing','done')),
    success boolean,
    error text
);
CREATE INDEX IF NOT EXISTS states_event ON states (event_id, id);

CREATE TABLE IF NOT EXISTS worker_health (
    worker text PRIMARY KEY,
    role text NOT NULL,
    seen_at timestamptz NOT NULL DEFAULT now(),
    slots integer NOT NULL,
    cpu_mcores integer,
    memory_bytes bigint,
    status jsonb NOT NULL DEFAULT '{}'
);
CREATE TABLE IF NOT EXISTS feed_health (
    feed text PRIMARY KEY,
    checked_at timestamptz NOT NULL DEFAULT now(),
    success boolean NOT NULL,
    checks bigint NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS scheduler_status (
    name text PRIMARY KEY,
    state text NOT NULL CHECK (state IN ('running','idle','success','error')),
    started_at timestamptz,
    finished_at timestamptz,
    last_success_at timestamptz,
    next_at timestamptz,
    detail text
);
CREATE TABLE IF NOT EXISTS osv_cache (
    endpoint text NOT NULL,
    ecosystem text NOT NULL,
    package text NOT NULL,
    version text NOT NULL,
    advisories jsonb NOT NULL,
    expires_at timestamptz NOT NULL,
    used_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (endpoint,ecosystem,package,version)
);
ALTER TABLE osv_cache ADD COLUMN IF NOT EXISTS refresh_after timestamptz;
CREATE INDEX IF NOT EXISTS osv_cache_expiry ON osv_cache(endpoint,expires_at);

CREATE TABLE IF NOT EXISTS resource_samples (
    date timestamptz NOT NULL DEFAULT clock_timestamp(),
    worker text NOT NULL,
    role text NOT NULL,
    cpu_mcores integer,
    memory_bytes bigint
);
CREATE INDEX IF NOT EXISTS resource_samples_date ON resource_samples(date);
CREATE TABLE IF NOT EXISTS scaling_events (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    date timestamptz NOT NULL DEFAULT now(),
    previous integer NOT NULL,
    target integer NOT NULL,
    waiting integer NOT NULL,
    active integer NOT NULL
);

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM settings WHERE key='event_migration') THEN
        WITH legacy AS (
            INSERT INTO events(scan_id,date,repository,image,reference,phase,success,error)
            SELECT id, observed_at, CASE WHEN kind='image' THEN 'docker-hub' ELSE 'maven-central' END,
                   CASE WHEN kind='image' THEN subject || '@' || version END, version,
                   CASE WHEN state IN ('done','error') THEN 'done' ELSE 'stored' END,
                   CASE WHEN state IN ('done','error') THEN state='done' END, error
            FROM scans
            RETURNING id,date,phase,success,error
        )
        INSERT INTO states(event_id,date,state,success,error)
        SELECT id,date,phase,success,error FROM legacy;
        UPDATE scans SET state='queued', available_at=now(), attempts=0 WHERE state='running';
        INSERT INTO settings VALUES ('event_migration','true');
    END IF;
END $$;

DO $$
DECLARE entity text;
BEGIN
    FOREACH entity IN ARRAY ARRAY['settings','policies','policy_evaluations','scheduler_status','feed_health','scaling_events']
    LOOP
        EXECUTE format('DROP TRIGGER IF EXISTS osa_audit ON %I',entity);
        EXECUTE format('CREATE TRIGGER osa_audit AFTER INSERT OR UPDATE OR DELETE ON %I FOR EACH ROW EXECUTE FUNCTION osa_audit_change()',entity);
    END LOOP;
END $$;

ALTER TABLE events ADD COLUMN IF NOT EXISTS observation_id uuid;
CREATE UNIQUE INDEX IF NOT EXISTS events_observation_id ON events(observation_id);

CREATE TABLE IF NOT EXISTS image_results (
    digest text PRIMARY KEY CHECK(digest ~ '^sha256:[a-f0-9]{64}$'),
    scanned_at timestamptz NOT NULL DEFAULT now(),
    scanner text NOT NULL DEFAULT 'Trivy 0.69.3',
    findings jsonb NOT NULL,
    inventory jsonb NOT NULL,
    feeds jsonb NOT NULL
);
CREATE INDEX IF NOT EXISTS image_results_date ON image_results(scanned_at);
CREATE TABLE IF NOT EXISTS image_result_versions (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    digest text NOT NULL,
    scanned_at timestamptz NOT NULL DEFAULT now(),
    scanner text NOT NULL DEFAULT 'Trivy 0.69.3',
    findings jsonb NOT NULL,
    inventory jsonb NOT NULL,
    feeds jsonb NOT NULL
);
CREATE INDEX IF NOT EXISTS image_versions_digest ON image_result_versions(digest,scanned_at DESC);
ALTER TABLE image_results ADD COLUMN IF NOT EXISTS result_id uuid;
CREATE TABLE IF NOT EXISTS image_scan_leases (
    digest text PRIMARY KEY,
    event_id bigint NOT NULL,
    lease_until timestamptz NOT NULL
);
ALTER TABLE events ADD COLUMN IF NOT EXISTS result_digest text;
ALTER TABLE policy_evaluations ADD COLUMN IF NOT EXISTS image_digest text;
ALTER TABLE policy_evaluations ADD COLUMN IF NOT EXISTS image_result_id uuid;
CREATE INDEX IF NOT EXISTS policy_evaluations_image_result ON policy_evaluations(image_result_id) WHERE image_result_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS policy_evaluations_image_digest ON policy_evaluations(image_digest) WHERE image_result_id IS NULL AND image_digest IS NOT NULL;
INSERT INTO settings(key,value) VALUES('retention',
    '{"enabled":true,"image_days":30,"event_days":90,"log_days":30,"audit_days":90}')
ON CONFLICT(key) DO NOTHING;
INSERT INTO image_results(digest,scanned_at,findings,inventory,feeds)
SELECT DISTINCT ON(version) version,updated_at,findings,inventory,feed_config
FROM scans WHERE kind='image' AND state='done' AND version ~ '^sha256:[a-f0-9]{64}$'
ORDER BY version,updated_at DESC ON CONFLICT(digest) DO NOTHING;
INSERT INTO image_result_versions(digest,scanned_at,scanner,findings,inventory,feeds)
SELECT r.digest,r.scanned_at,r.scanner,r.findings,r.inventory,r.feeds FROM image_results r
WHERE r.result_id IS NULL AND NOT EXISTS (
    SELECT 1 FROM image_result_versions v WHERE v.digest=r.digest AND v.scanned_at=r.scanned_at
);
UPDATE image_results r SET result_id=v.id FROM image_result_versions v
WHERE r.result_id IS NULL AND v.digest=r.digest AND v.scanned_at=r.scanned_at;
CREATE TABLE IF NOT EXISTS download_attempts (
    id uuid PRIMARY KEY,
    date timestamptz NOT NULL,
    uri text NOT NULL,
    kind text NOT NULL,
    source text NOT NULL,
    subject text NOT NULL,
    version text NOT NULL,
    repository text NOT NULL,
    resolved boolean NOT NULL DEFAULT false,
    error text,
    available_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS download_attempts_pending ON download_attempts(available_at) WHERE NOT resolved;
CREATE INDEX IF NOT EXISTS download_attempts_date ON download_attempts(date);
CREATE INDEX IF NOT EXISTS download_attempts_composer_unmapped ON download_attempts(date DESC,id)
    WHERE NOT resolved AND kind='composer' AND error='composer_binding_missing';
CREATE INDEX IF NOT EXISTS download_attempts_summary ON download_attempts(resolved) INCLUDE(error);
ALTER TABLE download_attempts ADD COLUMN IF NOT EXISTS run_id text;
ALTER TABLE download_attempts ADD COLUMN IF NOT EXISTS attempt_seq bigint;
ALTER TABLE download_attempts ADD COLUMN IF NOT EXISTS response_digest text;
ALTER TABLE download_attempts ADD COLUMN IF NOT EXISTS response_status integer;
CREATE INDEX IF NOT EXISTS download_attempts_run ON download_attempts(run_id,attempt_seq) WHERE run_id IS NOT NULL;
CREATE TABLE IF NOT EXISTS download_components (
    attempt_id uuid NOT NULL REFERENCES download_attempts(id) ON DELETE CASCADE,
    observation_id uuid NOT NULL,
    PRIMARY KEY(attempt_id,observation_id)
);
CREATE INDEX IF NOT EXISTS download_components_observation ON download_components(observation_id);
CREATE INDEX IF NOT EXISTS events_retention_date ON events(date) WHERE phase='done';
CREATE TABLE IF NOT EXISTS ingress_runs (
    run_id text PRIMARY KEY,
    registered bigint NOT NULL DEFAULT 0,
    analyzed bigint NOT NULL DEFAULT 0,
    reused bigint NOT NULL DEFAULT 0,
    failed bigint NOT NULL DEFAULT 0
);
