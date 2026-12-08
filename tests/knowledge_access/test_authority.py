"""依 CSIT 67ec06e5 正式契約建立的合成 fixtures，非真實 E2E。"""
import copy
from datetime import datetime, timezone
import json
import unittest
import uuid
import httpx
from src.csit_access import AuthorityClient, ResourceRef, RULES, policy_hash, validate_policy
from src.knowledge_access import AccessContext, AccessDenied, Principal


def policy(ref=None, **overrides):
    ref = ref or ResourceRef(str(uuid.uuid4()), 1, "VendorFile", str(uuid.uuid4()))
    value = dict(schemaVersion="1.0", sourceSystem="CSIT", documentId=ref.document_id,
        version=ref.version, sourceType=ref.source_type, sourceEntityId=ref.source_entity_id or ref.document_id,
        owningDepartment="RD-A", accessScope="DepartmentExclusive",
        approvedGrants=dict(sharedTechnicalApproved=False, departments=[], accounts=[]), permissionVersion=1,
        effectiveStatus="Active", isRevoked=False, revokedAt=None, isCurrentVersion=True, currentVersion=ref.version,
        publicationStatus="Published", approvalMode="Approved", derivedFromLlm=False,
        policyUpdatedAt="2026-12-02T00:00:00+00:00", enforcementRules=dict(RULES))
    value.update(overrides)
    value["policyHash"] = policy_hash(value)
    return value


def subject(department="RD-A", roles="RdApplicant"):
    return Principal.from_verified_claims("https://identity.example.test/", str(uuid.uuid4()),
        dict(account="synthetic", department=department, csit_roles=roles, security_version=2, authorization_version=3, km_role="User", km_authorization_version=7))


class Fence:
    def __init__(self): self.values = {}
    def observe(self, value):
        key = (value["documentId"], value["version"], value["sourceType"])
        old = self.values.get(key)
        if old and (value["permissionVersion"] < old[0] or (value["permissionVersion"] == old[0] and value["policyHash"] != old[1])):
            raise AccessDenied("KM_SOURCE_POLICY_STALE")
        self.values[key] = (value["permissionVersion"], value["policyHash"])


class Auth:
    def headers(self, scopes):
        assert scopes == ("csit.document.read",)
        return {"Authorization":"Bearer synthetic-service"}
    def close(self): pass


def fixture_context(who, policies):
    def handler(request):
        if request.url.path.endswith("km-access-status"):
            value=dict(subject=who.subject,account=who.account,department=who.department,
                identityCategory='CsitStaff' if 'CsitStaff' in who.roles else 'RdApplicant',
                isActive=True,csitAccessActive=True,kmAccessStatus='Active',kmRole=who.km_role,
                securityVersion=who.security_version,kmAuthorizationVersion=who.km_authorization_version,
                csitAuthorizationVersion=who.authorization_version,checkedAtUtc=datetime.now(timezone.utc).isoformat())
        elif request.url.path.endswith("access-status"):
            value = dict(schemaVersion="1.0", sourceSystem="CSIT", subject=who.subject, account=who.account,
                department=who.department, accessScope="CsitStaff" if "CsitStaff" in who.roles else "RdApplicant",
                isCsitInternal="CsitStaff" in who.roles, isAdmin="Admin" in who.roles, isTeamLeader=False,
                isActive=True, securityVersion=who.security_version, authorizationVersion=who.authorization_version,
                checkedAtUtc=datetime.now(timezone.utc).isoformat(), enforcementRules=dict(
                    adminBypassesDepartmentIsolation=False,teamLeaderBypassesDepartmentIsolation=False,rejectOnVersionMismatch=True))
        else:
            did = request.url.path.split("/")[-2]
            value = policies.get((did, int(request.url.params["version"]), request.url.params["sourceType"]))
            if value is None: return httpx.Response(404, headers={"Cache-Control":"no-store"})
        return httpx.Response(200, json=value, headers={"Cache-Control":"no-store"})
    client = AuthorityClient("https://csit.example.test", Auth(), Fence(), httpx.MockTransport(handler))
    context = AccessContext(who, client.verify, lambda p,k,r: client.grant(p, context.references[k,r], k, r))
    return context, client


class AuthorityTests(unittest.TestCase):
    def test_reference_and_hash_validation(self):
        value = policy()
        validate_policy(value, ResourceRef(value["documentId"], 1, "VendorFile", value["sourceEntityId"]))
        for field, changed in [("policyHash","0"*64), ("sourceSystem","OTHER"), ("schemaVersion","unknown"), ("permissionVersion",0)]:
            bad = {**value, field:changed}
            with self.subTest(field=field), self.assertRaises(AccessDenied): validate_policy(bad)

    def test_document_version_type_and_entity_must_match(self):
        value = policy()
        for ref in [ResourceRef(str(uuid.uuid4()),1,"VendorFile"), ResourceRef(value["documentId"],2,"VendorFile"),
                    ResourceRef(value["documentId"],1,"TestReport"), ResourceRef(value["documentId"],1,"VendorFile",str(uuid.uuid4()))]:
            with self.subTest(reference=ref), self.assertRaises(AccessDenied): validate_policy(value, ref)

    def check(self, who, value, allowed):
        ref = ResourceRef(value["documentId"], value["version"], value["sourceType"], value["sourceEntityId"])
        context, client = fixture_context(who, {(ref.document_id,ref.version,ref.source_type):value})
        self.addCleanup(client.close)
        context.register("fixture", "v1", ref)
        if allowed: return context.require("fixture", "v1")
        with self.assertRaises(AccessDenied): context.require("fixture", "v1")

    def test_shared_technical_for_all_authorized_departments(self):
        value = policy(accessScope="SharedTechnical", approvedGrants=dict(sharedTechnicalApproved=True,departments=[],accounts=[]))
        for dept, role in [("CSIT","CsitStaff"),("RD-A","RdApplicant"),("RD-B","RdApplicant")]:
            with self.subTest(department=dept): self.check(subject(dept,role),value,True)

    def test_only_non_report_department_exclusive_accepts_explicit_grants(self):
        grants = dict(sharedTechnicalApproved=False,departments=["RD-B"],accounts=["synthetic"])
        self.check(subject("RD-B"), policy(approvedGrants=grants), True)
        value = policy(ResourceRef(str(uuid.uuid4()),1,"TestReport"),approvedGrants=grants)
        self.check(subject("RD-B"), value, False)
        self.check(subject("CSIT","CsitStaff Admin"), value, False)
        self.check(subject("RD-A"), value, True)

    def test_csit_internal_grants_and_approval_bypass_never_allow_external_users(self):
        value = policy(accessScope="CsitInternal", approvalMode="ApprovalBypassed",
                       approvedGrants=dict(sharedTechnicalApproved=False,departments=["RD-A"],accounts=["synthetic"]))
        self.check(subject(),value,False)
        self.check(subject("CSIT","CsitStaff"),value,True)

    def test_unknown_revoked_superseded_inactive_and_missing_department_deny(self):
        for overrides in [dict(accessScope="Unclassified"),dict(effectiveStatus="UNKNOWN"),dict(isRevoked=True),
            dict(isCurrentVersion=False),dict(publicationStatus="Inactive"),dict(effectiveStatus="Superseded"),
            dict(owningDepartment=None),dict(derivedFromLlm=True),dict(accessScope="SharedTechnical")]:
            with self.subTest(overrides=overrides): self.check(subject(),policy(**overrides),False)

    def test_failed_source_never_reuses_a_previously_valid_policy(self):
        value = policy(); modes = [200]
        def handler(request): return httpx.Response(modes[0],json=value,headers={"Cache-Control":"no-store"})
        client=AuthorityClient("https://csit.example.test",Auth(),Fence(),httpx.MockTransport(handler));self.addCleanup(client.close)
        ref=ResourceRef(value["documentId"],1,"VendorFile",value["sourceEntityId"])
        client.policy(ref)
        for status in [403,404,500,503]:
            modes[0]=status
            with self.subTest(status=status),self.assertRaises(AccessDenied):client.policy(ref)

    def test_no_store_is_required_and_older_permission_version_is_rejected(self):
        value=policy(permissionVersion=3);headers={"Cache-Control":"no-store"}
        client=AuthorityClient("https://csit.example.test",Auth(),Fence(),httpx.MockTransport(lambda _:httpx.Response(200,json=value,headers=headers)))
        self.addCleanup(client.close);ref=ResourceRef(value["documentId"],1,"VendorFile",value["sourceEntityId"])
        client.policy(ref)
        value.update(policy(ref,permissionVersion=2))
        with self.assertRaises(AccessDenied):client.policy(ref)
        headers.clear()
        with self.assertRaises(AccessDenied):client.policy(ref)

    def test_live_identity_versions_are_required(self):
        who=subject();context,client=fixture_context(who,{})
        self.addCleanup(client.close);self.assertTrue(client.verify(who))
        import dataclasses
        self.assertFalse(client.verify(dataclasses.replace(who,authorization_version=4)))

    def test_contract_policy_can_be_carried_by_existing_request_models(self):
        from src.csit_integration_v1.v2_models import DocumentJobRequest, MetadataChangeRequest
        did=str(uuid.uuid4());when="2026-12-02T00:00:00Z"
        body=dict(schemaVersion="2.0",eventId=str(uuid.uuid4()),csitJobId=str(uuid.uuid4()),sourceSystem="CSIT",
            eventType="VendorFileArchived",source=dict(type="VendorFile",entityId=did),classification={},occurredAt=when,
            document=dict(id=did,version=1,originalFileName="synthetic.txt",contentType="text/plain",sizeBytes=32,
                sha256="a"*64,archivedAt=when,approval=dict(mode="Approved",referenceId=str(uuid.uuid4()),approvedAt=when)))
        ref=ResourceRef(did,1,"VendorFile",did)
        body['accessPolicy']=policy(ref)
        parsed=DocumentJobRequest.model_validate(body);self.assertEqual(parsed.model_dump(mode='json')['accessPolicy'],body['accessPolicy'])
        changed=dict(schemaVersion="2.0",changeId=str(uuid.uuid4()),sourceSystem="CSIT",sourceType="VendorFile",
            sourceEntityId=did,documentId=did,version=1,sourceRevision=2,occurredAt=when,classification={},attributes={},
            changedFields=["accessPolicy"],accessPolicy=body['accessPolicy'])
        MetadataChangeRequest.model_validate(changed)
        body.pop('accessPolicy')
        self.assertNotIn('accessPolicy',DocumentJobRequest.model_validate(body).model_dump(mode='json'))

    def test_adapter_rejects_http_aged_oversized_and_stale_identity_responses(self):
        from datetime import timedelta
        with self.assertRaises(AccessDenied):
            AuthorityClient("http://csit.example.test", Auth(), Fence())
        value = policy()
        ref = ResourceRef(value["documentId"], 1, "VendorFile", value["sourceEntityId"])
        aged = AuthorityClient("https://csit.example.test", Auth(), Fence(),
            httpx.MockTransport(lambda _: httpx.Response(200, json=value, headers={"Cache-Control":"no-store","Age":"1"})))
        self.addCleanup(aged.close)
        with self.assertRaises(AccessDenied): aged.policy(ref)
        big = AuthorityClient("https://csit.example.test", Auth(), Fence(),
            httpx.MockTransport(lambda _: httpx.Response(200, content=b"x"*(130*1024), headers={"Cache-Control":"no-store"})))
        self.addCleanup(big.close)
        with self.assertRaises(AccessDenied): big.policy(ref)
        bad_rules = policy()
        bad_rules["enforcementRules"] = {**RULES, "adminBypassesDepartmentIsolation": True}
        bad_rules["policyHash"] = policy_hash(bad_rules)
        with self.assertRaises(AccessDenied): validate_policy(bad_rules, ref)
        who = subject()
        stale_ts = (datetime.now(timezone.utc) - timedelta(seconds=120)).isoformat()
        stale_id = AuthorityClient("https://csit.example.test", Auth(), Fence(),
            httpx.MockTransport(lambda _: httpx.Response(200, headers={"Cache-Control":"no-store"}, json=dict(
                schemaVersion="1.0", sourceSystem="CSIT", subject=who.subject, account=who.account,
                department=who.department, accessScope="RdApplicant", isCsitInternal=False, isAdmin=False,
                isTeamLeader=False, isActive=True, securityVersion=who.security_version,
                authorizationVersion=who.authorization_version, checkedAtUtc=stale_ts,
                enforcementRules=dict(adminBypassesDepartmentIsolation=False, teamLeaderBypassesDepartmentIsolation=False, rejectOnVersionMismatch=True)))))
        self.addCleanup(stale_id.close)
        with self.assertRaises(AccessDenied): stale_id.identity(who.subject)

    def test_equipment_analysis_route_accepts_text_apparatus_id_and_enforces_manifest_acl(self):
        from fastapi import FastAPI
        from fastapi.testclient import TestClient
        from unittest.mock import patch
        from src.web_api import zone_routes
        from src.knowledge_access import knowledge_scope
        d1, d2 = str(uuid.uuid4()), str(uuid.uuid4())
        r1, r2 = ResourceRef(d1, 1, "EquipmentAttachment", d1), ResourceRef(d2, 1, "EquipmentAttachment", d2)
        p_ok = policy(r1, owningDepartment="RD-A")
        p_deny = policy(r2, owningDepartment="RD-B")
        who = subject("RD-A")
        ctx, cli = fixture_context(who, {(d1,1,"EquipmentAttachment"): p_ok, (d2,1,"EquipmentAttachment"): p_deny})
        self.addCleanup(cli.close)
        req_ok, req_mix = str(uuid.uuid4()), str(uuid.uuid4())
        class FakeCursor:
            def __init__(self, rows): self._rows = rows
            def fetchall(self): return self._rows
            def fetchone(self): return self._rows[0] if self._rows else None
        class FakeConn:
            def __enter__(self): return self
            def __exit__(self, *_): return False
            def execute(self, sql, params):
                if "km_csit_equipment_aggregate_requests WHERE apparatus_id" in sql:
                    assert params == ("SYNTH-EQ-DEV-ISO-001",)
                    return FakeCursor([
                        {"request_id": req_ok, "request_payload": {"documents": [{"fileId": d1, "version": 1}]}},
                        {"request_id": req_mix, "request_payload": {"documents": [{"fileId": d1, "version": 1}, {"fileId": d2, "version": 1}]}},
                    ])
                if "FROM km_csit_v2_jobs" in sql:
                    fid = params[0]
                    return FakeCursor([{"document_id": fid, "version": 1, "source_type": "EquipmentAttachment", "source_entity_id": fid}])
                return FakeCursor([{"result_json": {"overview": "SYNTH_ONLY_OK"}}])
        import sys, types
        fake_psycopg = types.ModuleType("psycopg")
        fake_psycopg.connect = lambda *a, **kw: FakeConn()
        fake_rows = types.ModuleType("psycopg.rows")
        fake_rows.dict_row = object()
        app = FastAPI(); app.include_router(zone_routes.router)
        with patch.dict("os.environ", {"KM_CSIT_DB_URL": "postgresql://dev_control_db/km_dev_iso_integration"}), \
             patch.dict(sys.modules, {"psycopg": fake_psycopg, "psycopg.rows": fake_rows}), \
             patch.object(zone_routes, "_identity", return_value={"sub": "u1", "role": "reader"}):
            with knowledge_scope(ctx):
                resp = TestClient(app).get("/api/zones/equipment/equipment/SYNTH-EQ-DEV-ISO-001/analyses")
                self.assertEqual(resp.status_code, 200, resp.text)
                self.assertEqual([a["requestId"] for a in resp.json()["analyses"]], [req_ok])
                bad = TestClient(app).get("/api/zones/equipment/equipment/%20bad%20/analyses")
                self.assertEqual(bad.status_code, 422)


if __name__ == "__main__":unittest.main()
