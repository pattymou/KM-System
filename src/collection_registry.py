"""One environment selection for ingestion, retrieval, supersession and deletion."""
from dataclasses import dataclass
import os
import re


@dataclass(frozen=True)
class CollectionRegistry:
    documents: str
    reports: tuple[str, ...]

    @classmethod
    def from_environment(cls, env=None):
        env = os.environ if env is None else env
        isolated = env.get("KM_ENV") == "dev_isolated"
        documents = env.get("KM_CSIT_DOCLIB_QDRANT_COLLECTION") or env.get("KM_CSIT_QDRANT_COLLECTION")
        reports = tuple(dict.fromkeys(filter(None, (
            env.get("KM_CSIT_QDRANT_COLLECTION"), env.get("KM_REPORT_QDRANT_COLLECTION")))))
        if isolated:
            namespace = env.get("KM_COLLECTION_NAMESPACE", "")
            if not documents or not namespace:
                raise ValueError("isolated collection registry is required")
            if any(not name.startswith(namespace) for name in (documents, *reports)):
                raise ValueError("collection outside isolated namespace")
        else:
            documents = documents or "km_csit_docs"
            reports = reports or ("knowledge_base", "ai_km_knowledge_v1")
        if any(not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", name) for name in (documents, *reports)):
            raise ValueError("invalid collection name")
        return cls(documents, reports)

    def sources(self):
        names = tuple(dict.fromkeys((self.documents, *self.reports)))
        return tuple((name, "dense" if name == "ai_km_knowledge_v1" else None,
                      "chunk_text" if name == "ai_km_knowledge_v1" else "content",
                      (("source_system", "CSIT"),) if name == "ai_km_knowledge_v1" else ()) for name in names)
