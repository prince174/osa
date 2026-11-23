-- EXPERIMENT ONLY: never loaded by schema.sql or production deployment helpers.
-- Run on a disposable DB. Bootstrap blocks writers while rebuilding the projection.
-- Raw rebuild is not a rolling-upgrade protocol for active projection readers.
-- The separate projection_readiness_proto installer skips a valid completed revision.
BEGIN;
LOCK TABLE events IN SHARE ROW EXCLUSIVE MODE;
CREATE TABLE IF NOT EXISTS repository_event_projection_proto (
    event_id bigint PRIMARY KEY,
    repository text NOT NULL,
    scan_id bigint NOT NULL,
    date timestamptz NOT NULL,
    nexus_path boolean NOT NULL,
    registry_path boolean NOT NULL
);
TRUNCATE repository_event_projection_proto;
INSERT INTO repository_event_projection_proto
SELECT id,repository,scan_id,date,
       starts_with(reference,'/repository/' || repository || '/'),starts_with(reference,'/v2/')
FROM events;

CREATE OR REPLACE FUNCTION repository_projection_insert_proto() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    INSERT INTO repository_event_projection_proto
    SELECT id,repository,scan_id,date,
           starts_with(reference,'/repository/' || repository || '/'),starts_with(reference,'/v2/')
    FROM projection_new ORDER BY id
    ON CONFLICT(event_id) DO UPDATE SET repository=excluded.repository,scan_id=excluded.scan_id,
      date=excluded.date,nexus_path=excluded.nexus_path,registry_path=excluded.registry_path;
    RETURN NULL;
END $$;
CREATE OR REPLACE FUNCTION repository_projection_delete_proto() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    DELETE FROM repository_event_projection_proto p USING projection_old o WHERE p.event_id=o.id;
    RETURN NULL;
END $$;
CREATE OR REPLACE FUNCTION repository_projection_update_proto() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    DELETE FROM repository_event_projection_proto p USING projection_old o
    WHERE p.event_id=o.id AND NOT EXISTS(SELECT 1 FROM projection_new n WHERE n.id=o.id);
    INSERT INTO repository_event_projection_proto
    SELECT n.id,n.repository,n.scan_id,n.date,
           starts_with(n.reference,'/repository/' || n.repository || '/'),starts_with(n.reference,'/v2/')
    FROM projection_new n LEFT JOIN projection_old o ON o.id=n.id
    WHERE o.id IS NULL OR ROW(n.repository,n.scan_id,n.date,n.reference)
                           IS DISTINCT FROM ROW(o.repository,o.scan_id,o.date,o.reference)
    ORDER BY n.id
    ON CONFLICT(event_id) DO UPDATE SET repository=excluded.repository,scan_id=excluded.scan_id,
      date=excluded.date,nexus_path=excluded.nexus_path,registry_path=excluded.registry_path;
    RETURN NULL;
END $$;
CREATE OR REPLACE FUNCTION repository_projection_truncate_proto() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    TRUNCATE repository_event_projection_proto;
    RETURN NULL;
END $$;
DROP TRIGGER IF EXISTS repository_projection_insert_proto ON events;
CREATE TRIGGER repository_projection_insert_proto AFTER INSERT ON events
REFERENCING NEW TABLE AS projection_new FOR EACH STATEMENT EXECUTE FUNCTION repository_projection_insert_proto();
DROP TRIGGER IF EXISTS repository_projection_delete_proto ON events;
CREATE TRIGGER repository_projection_delete_proto AFTER DELETE ON events
REFERENCING OLD TABLE AS projection_old FOR EACH STATEMENT EXECUTE FUNCTION repository_projection_delete_proto();
DROP TRIGGER IF EXISTS repository_projection_update_proto ON events;
CREATE TRIGGER repository_projection_update_proto AFTER UPDATE ON events
REFERENCING OLD TABLE AS projection_old NEW TABLE AS projection_new FOR EACH STATEMENT EXECUTE FUNCTION repository_projection_update_proto();
DROP TRIGGER IF EXISTS repository_projection_truncate_proto ON events;
CREATE TRIGGER repository_projection_truncate_proto AFTER TRUNCATE ON events
FOR EACH STATEMENT EXECUTE FUNCTION repository_projection_truncate_proto();
COMMIT;
