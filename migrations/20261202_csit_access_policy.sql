-- Persistent anti-replay fence; never a fallback source of positive ACL decisions.
CREATE TABLE IF NOT EXISTS km_csit_access_policy_fences (
    document_id UUID NOT NULL,
    document_version INTEGER NOT NULL CHECK (document_version > 0),
    source_type TEXT NOT NULL,
    permission_version INTEGER NOT NULL CHECK (permission_version > 0),
    policy_hash TEXT NOT NULL CHECK (policy_hash ~ '^[0-9a-f]{64}$'),
    PRIMARY KEY (document_id, document_version, source_type)
);
