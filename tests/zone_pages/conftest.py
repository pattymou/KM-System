"""Existing zone regression fixtures now carry the actual CSIT ACL contract."""
import sys
from pathlib import Path
import uuid
import pytest
from src.knowledge_access import knowledge_scope
from src.csit_access import ResourceRef
sys.path.append(str(Path(__file__).resolve().parents[1]/"knowledge_access"))
from test_authority import policy, subject, fixture_context


@pytest.fixture(autouse=True)
def source_authority():
    from .test_zone_pages import ROWS
    from src.zone_pages.catalog import identity
    policies = {}
    references = []
    for collection, payload in ROWS:
        ident=identity(collection,payload)
        did = payload.get("document_id") or payload.get("document_file_id")
        version=payload.get("document_version",1)
        if payload.get("source_record_id"):
            did,_,suffix=payload['source_record_id'].rpartition(':v');version=int(suffix)
        ref=ResourceRef(did,int(version),ident['source_type'],payload.get('source_entity_id'))
        # Version-history metadata belongs to a separate security expectation;
        # normal current document behavior retains all existing assertions.
        state=payload.get('index_state','Active')
        value=policy(ref,owningDepartment='CSIT',effectiveStatus=state,isCurrentVersion=state=='Active',
                     publicationStatus='Published' if state=='Active' else 'Superseded')
        policies[ref.document_id,ref.version,ref.source_type]=value
        references.append((f"{collection}:{ident['revision_id']}",ident['revision_id'],ref))
    report=ResourceRef(str(uuid.uuid5(uuid.NAMESPACE_DNS,'stats-fixture')),1,'TestReport')
    policies[report.document_id,1,report.source_type]=policy(report,owningDepartment='CSIT')
    references.append(('fixture-stats:report','r:1',report))
    context,client=fixture_context(subject('CSIT','CsitStaff'),policies)
    for key,revision,ref in references:context.register(key,revision,ref)
    with knowledge_scope(context):
        yield context
    client.close()
