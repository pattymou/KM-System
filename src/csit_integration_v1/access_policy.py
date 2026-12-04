"""Source policy intake fence; positive read decisions always pull CSIT live."""
from .errors import IntegrationError


def observe_event_policy(connection, payload):
    policy = payload.get("accessPolicy")
    if policy is None: return
    from src.csit_access import PolicyFence
    # The intake transaction owns this connection; preserve its atomicity.
    class Transaction:
        def __enter__(self): return connection
        def __exit__(self, *_): return False
    try:
        PolicyFence(lambda: Transaction()).observe(policy)
    except Exception:
        row = connection.execute("""SELECT permission_version,policy_hash FROM km_csit_access_policy_fences
            WHERE document_id=%s AND document_version=%s AND source_type=%s""",
            (policy["documentId"],policy["version"],policy["sourceType"])).fetchone()
        if row and row["permission_version"] > policy["permissionVersion"]:
            return  # out-of-order notification cannot overwrite a newer fence
        raise IntegrationError("ACCESS_POLICY_CONFLICT", "Authoritative policy version/hash conflict") from None


def require_processing_policy(job, source_type=None, *, enforce=False):
    import os
    if not enforce and os.getenv("KM_ENV") != "dev_isolated": return None
    from src.csit_access import authority_client, ResourceRef
    from src.knowledge_access import AccessDenied
    try:
        kind = source_type or job["source_type"]
        did = job.get("document_id") or job.get("document_file_id")
        policy = authority_client().policy(ResourceRef(str(did), int(job.get("version") or 1), kind,
                                       str(job["source_entity_id"]) if job.get("source_entity_id") else None))
        if (policy["effectiveStatus"] != "Active" or policy["publicationStatus"] != "Published"
            or not policy["isCurrentVersion"] or policy["isRevoked"] or policy["derivedFromLlm"]
            or policy["accessScope"] not in {"SharedTechnical","DepartmentExclusive","CsitInternal"}
            or (policy["accessScope"] == "SharedTechnical" and (not policy["approvedGrants"]["sharedTechnicalApproved"] or kind in {"TestReport","VerificationApplicationAttachment"}))
            or (kind == "TestReport" and (policy["accessScope"] != "DepartmentExclusive" or not policy["owningDepartment"]))):
            raise AccessDenied("KM_PROCESSING_SOURCE_REVOKED")
        return policy
    except AccessDenied as exc:
        raise IntegrationError(str(exc), "Source access policy could not authorize processing", str(exc) in {"KM_SOURCE_AUTHORITY_UNAVAILABLE","KM_SOURCE_POLICY_FENCE_UNAVAILABLE"}) from None
