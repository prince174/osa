-- Opt-in v1 bootstrap; use guarded installer, never rebuild a ready revision in place.
BEGIN;
LOCK TABLE events IN SHARE ROW EXCLUSIVE MODE;
CREATE TABLE IF NOT EXISTS repository_event_projection (
    event_id bigint PRIMARY KEY,
    repository text NOT NULL,
    scan_id bigint NOT NULL,
    date timestamptz NOT NULL,
    nexus_path boolean NOT NULL,
    registry_path boolean NOT NULL
);
TRUNCATE repository_event_projection;
INSERT INTO repository_event_projection
SELECT id,repository,scan_id,date,
       starts_with(reference,'/repository/' || repository || '/'),starts_with(reference,'/v2/')
FROM events;

CREATE OR REPLACE FUNCTION repository_projection_insert() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    INSERT INTO repository_event_projection
    SELECT id,repository,scan_id,date,
           starts_with(reference,'/repository/' || repository || '/'),starts_with(reference,'/v2/')
    FROM projection_new ORDER BY id
    ON CONFLICT(event_id) DO UPDATE SET repository=excluded.repository,scan_id=excluded.scan_id,
      date=excluded.date,nexus_path=excluded.nexus_path,registry_path=excluded.registry_path;
    RETURN NULL;
END $$;
CREATE OR REPLACE FUNCTION repository_projection_delete() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    DELETE FROM repository_event_projection p USING projection_old o WHERE p.event_id=o.id;
    RETURN NULL;
END $$;
CREATE OR REPLACE FUNCTION repository_projection_update() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    DELETE FROM repository_event_projection p USING projection_old o
    WHERE p.event_id=o.id AND NOT EXISTS(SELECT 1 FROM projection_new n WHERE n.id=o.id);
    INSERT INTO repository_event_projection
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
CREATE OR REPLACE FUNCTION repository_projection_truncate() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    TRUNCATE repository_event_projection;
    RETURN NULL;
END $$;
DROP TRIGGER IF EXISTS repository_projection_insert ON events;
CREATE TRIGGER repository_projection_insert AFTER INSERT ON events
REFERENCING NEW TABLE AS projection_new FOR EACH STATEMENT EXECUTE FUNCTION repository_projection_insert();
DROP TRIGGER IF EXISTS repository_projection_delete ON events;
CREATE TRIGGER repository_projection_delete AFTER DELETE ON events
REFERENCING OLD TABLE AS projection_old FOR EACH STATEMENT EXECUTE FUNCTION repository_projection_delete();
DROP TRIGGER IF EXISTS repository_projection_update ON events;
CREATE TRIGGER repository_projection_update AFTER UPDATE ON events
REFERENCING OLD TABLE AS projection_old NEW TABLE AS projection_new FOR EACH STATEMENT EXECUTE FUNCTION repository_projection_update();
DROP TRIGGER IF EXISTS repository_projection_truncate ON events;
CREATE TRIGGER repository_projection_truncate AFTER TRUNCATE ON events
FOR EACH STATEMENT EXECUTE FUNCTION repository_projection_truncate();
COMMIT;
