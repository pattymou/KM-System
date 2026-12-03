-- Only the isolated DEV numeric source index; no backfill or authority writes.
BEGIN;
CREATE INDEX IF NOT EXISTS km_csit_numeric_source_version
    ON km_csit_numeric_points (document_id, version);
COMMIT;
