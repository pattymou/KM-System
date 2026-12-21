"""Authorized source-content routes shared by Web readers and ingestion clients."""

# Never follow a payload downloadUrl; source identity selects a fixed route.
V2_DOWNLOAD_PATHS={"VerificationApplicationAttachment":"/api/integrations/km/v1/documents/{id}/versions/{version}/content",
    "TestReport":"/api/integrations/km/v1/documents/{id}/versions/{version}/content",
    "VendorFile":"/api/integrations/km/v1/vendor-files/{id}/content",
    "EquipmentAttachment":"/api/integrations/km/v1/equipment-documents/{id}/content",
    "DocumentLibraryFile":"/api/integrations/km/v1/document-library/files/{id}/content"}
