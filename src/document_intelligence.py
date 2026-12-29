"""Fail-closed document detection and source-location contract for WP10A.

The module stops at a validated route plan. It does not invoke OCR or an LLM,
write files, mutate a database, or create a Knowledge Package record.
"""

from __future__ import annotations

import csv
import io
import posixpath
import zipfile
from dataclasses import dataclass
from enum import Enum
from pathlib import PurePosixPath
from types import MappingProxyType
from typing import Mapping


class DocumentIntelligenceError(ValueError):
    """Stable error that does not disclose filenames, paths, or content."""

    def __init__(self, code: str, message: str) -> None:
        self.code = code
        super().__init__(f"{code}: {message}")


class DocumentType(str, Enum):
    TEXT = "text"
    IMAGE = "image"
    PDF = "pdf"
    OFFICE = "office"
    TABLE = "table"
    EXCEL = "excel"
    MIXED = "mixed"


class LocatorKind(str, Enum):
    DOCUMENT = "document"
    PDF_PAGE = "pdf_page"
    IMAGE_REGION = "image_region"
    OFFICE_PART = "office_part"
    EXCEL_CELL = "excel_cell"
    EXCEL_RANGE = "excel_range"


@dataclass(frozen=True, slots=True)
class SourceLocator:
    """Logical source position; local filesystem paths are never stored."""

    document_id: str
    kind: LocatorKind
    page: int | None = None
    region: str | None = None
    sheet: str | None = None
    cell: str | None = None
    cell_range: str | None = None
    part: str | None = None

    def __post_init__(self) -> None:
        logical_id = self.document_id.strip()
        if not logical_id or "/" in logical_id or "\\" in logical_id:
            raise DocumentIntelligenceError(
                "INVALID_DOCUMENT_ID", "document_id must be a logical identifier"
            )
        if self.page is not None and self.page < 1:
            raise DocumentIntelligenceError("INVALID_PAGE", "page must be positive")
        if self.kind == LocatorKind.PDF_PAGE and self.page is None:
            raise DocumentIntelligenceError("MISSING_PAGE", "pdf_page locator requires page")
        if self.kind in {LocatorKind.EXCEL_CELL, LocatorKind.EXCEL_RANGE} and not (
            self.sheet and self.sheet.strip()
        ):
            raise DocumentIntelligenceError("MISSING_SHEET", "Excel locator requires sheet")
        if self.kind == LocatorKind.EXCEL_CELL and not (self.cell and self.cell.strip()):
            raise DocumentIntelligenceError("MISSING_CELL", "excel_cell locator requires cell")
        if self.kind == LocatorKind.EXCEL_RANGE and not (
            self.cell_range and self.cell_range.strip()
        ):
            raise DocumentIntelligenceError("MISSING_RANGE", "excel_range locator requires range")

    def as_dict(self) -> dict[str, object]:
        return {
            key: value
            for key, value in {
                "document_id": self.document_id,
                "kind": self.kind.value,
                "page": self.page,
                "region": self.region,
                "sheet": self.sheet,
                "cell": self.cell,
                "range": self.cell_range,
                "part": self.part,
            }.items()
            if value is not None
        }


@dataclass(frozen=True, slots=True)
class DocumentRoutePlan:
    """Validated, deterministic output boundary for later routing."""

    document_id: str
    document_type: DocumentType
    primary_type: DocumentType
    route: str
    requires_ocr: bool
    source_locator: SourceLocator
    package_schema_version: str = "1.0"
    validation_required: bool = True
    database_mutation_performed: bool = False

    def as_dict(self) -> dict[str, object]:
        return {
            "document_id": self.document_id,
            "document_type": self.document_type.value,
            "primary_type": self.primary_type.value,
            "route": self.route,
            "requires_ocr": self.requires_ocr,
            "source_locator": self.source_locator.as_dict(),
            "package_schema_version": self.package_schema_version,
            "validation_required": self.validation_required,
            "database_mutation_performed": self.database_mutation_performed,
        }


@dataclass(frozen=True, slots=True)
class DetectionPolicy:
    """Configurable allowlist and bounded inspection policy."""

    extensions: Mapping[str, tuple[DocumentType, str]]
    max_inspection_bytes: int = 32 * 1024 * 1024
    max_office_members: int = 20_000

    def __post_init__(self) -> None:
        if self.max_inspection_bytes < 1 or self.max_office_members < 1:
            raise ValueError("inspection limits must be positive")


@dataclass(frozen=True, slots=True)
class _Signature:
    primary_type: DocumentType
    media_type: str
    has_embedded_media: bool = False


_DEFAULT_EXTENSIONS = {
    ".txt": (DocumentType.TEXT, "text/plain"),
    ".md": (DocumentType.TEXT, "text/markdown"),
    ".json": (DocumentType.TEXT, "application/json"),
    ".xml": (DocumentType.TEXT, "application/xml"),
    ".html": (DocumentType.TEXT, "text/html"),
    ".yaml": (DocumentType.TEXT, "application/yaml"),
    ".yml": (DocumentType.TEXT, "application/yaml"),
    ".log": (DocumentType.TEXT, "text/plain"),
    ".csv": (DocumentType.TABLE, "text/csv"),
    ".tsv": (DocumentType.TABLE, "text/tab-separated-values"),
    ".pdf": (DocumentType.PDF, "application/pdf"),
    ".docx": (
        DocumentType.OFFICE,
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ),
    ".pptx": (
        DocumentType.OFFICE,
        "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    ),
    ".xlsx": (
        DocumentType.EXCEL,
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ),
    ".xlsm": (DocumentType.EXCEL, "application/vnd.ms-excel.sheet.macroenabled.12"),
    ".png": (DocumentType.IMAGE, "image/png"),
    ".jpg": (DocumentType.IMAGE, "image/jpeg"),
    ".jpeg": (DocumentType.IMAGE, "image/jpeg"),
    ".gif": (DocumentType.IMAGE, "image/gif"),
    ".webp": (DocumentType.IMAGE, "image/webp"),
}

DEFAULT_DETECTION_POLICY = DetectionPolicy(MappingProxyType(_DEFAULT_EXTENSIONS))


def _logical_name(filename: str) -> str:
    value = str(filename or "").replace("\\", "/")
    name = posixpath.basename(value).strip()
    if not name or name in {".", ".."}:
        raise DocumentIntelligenceError("MISSING_FILENAME", "filename is required")
    return name


def _extension(filename: str) -> str:
    return PurePosixPath(_logical_name(filename)).suffix.lower()


def _zip_signature(content: bytes, policy: DetectionPolicy) -> _Signature | None:
    if not content.startswith(b"PK\x03\x04"):
        return None
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as archive:
            members = archive.infolist()
            if len(members) > policy.max_office_members:
                raise DocumentIntelligenceError(
                    "CONTAINER_LIMIT_EXCEEDED", "Office container member limit exceeded"
                )
            names = tuple(member.filename.lower() for member in members)
    except DocumentIntelligenceError:
        raise
    except (OSError, zipfile.BadZipFile):
        raise DocumentIntelligenceError("INVALID_CONTAINER", "Office container is invalid") from None
    if "[content_types].xml" not in names:
        raise DocumentIntelligenceError(
            "UNKNOWN_CONTAINER", "ZIP container is not a supported Office document"
        )
    has_media = any("/media/" in f"/{name}" or name.startswith("media/") for name in names)
    if any(name.startswith("xl/") for name in names):
        macro = "xl/vbaproject.bin" in names
        media_type = (
            "application/vnd.ms-excel.sheet.macroenabled.12"
            if macro
            else "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        )
        return _Signature(DocumentType.EXCEL, media_type, has_media)
    if any(name.startswith("word/") for name in names):
        return _Signature(
            DocumentType.OFFICE,
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            has_media,
        )
    if any(name.startswith("ppt/") for name in names):
        return _Signature(
            DocumentType.OFFICE,
            "application/vnd.openxmlformats-officedocument.presentationml.presentation",
            has_media,
        )
    raise DocumentIntelligenceError("UNKNOWN_OFFICE", "Office container type is not allowlisted")


def _image_signature(content: bytes) -> str | None:
    if content.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if content.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if content.startswith((b"GIF87a", b"GIF89a")):
        return "image/gif"
    if len(content) >= 12 and content.startswith(b"RIFF") and content[8:12] == b"WEBP":
        return "image/webp"
    return None


def _looks_like_table(content: bytes, extension: str) -> bool:
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        return False
    delimiter = "\t" if extension == ".tsv" else None
    sample = text[:8192]
    try:
        dialect = csv.excel_tab if delimiter else csv.Sniffer().sniff(sample, delimiters=",;|")
        rows = list(csv.reader(io.StringIO(sample), dialect))
    except (csv.Error, UnicodeError):
        return False
    return len(rows) >= 2 and len(rows[0]) >= 2 and len(rows[0]) == len(rows[1])


def _text_signature(content: bytes) -> bool:
    if not content:
        return True
    if b"\x00" in content[:8192]:
        return False
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        return False
    sample = text[:8192]
    return sum(char.isprintable() or char in "\r\n\t" for char in sample) / max(1, len(sample)) >= 0.90


def _detected_signature(content: bytes, extension: str, policy: DetectionPolicy) -> _Signature:
    if content.startswith(b"%PDF-"):
        return _Signature(DocumentType.PDF, "application/pdf")
    image_mime = _image_signature(content)
    if image_mime:
        return _Signature(DocumentType.IMAGE, image_mime)
    container = _zip_signature(content, policy)
    if container:
        return container
    if extension in {".csv", ".tsv"} and _looks_like_table(content, extension):
        return _Signature(DocumentType.TABLE, policy.extensions[extension][1])
    if _text_signature(content):
        return _Signature(DocumentType.TEXT, policy.extensions.get(extension, (DocumentType.TEXT, "text/plain"))[1])
    raise DocumentIntelligenceError("UNSUPPORTED_CONTENT", "content signature is not allowlisted")


def _declared_mime_matches(supplied: str, expected: str) -> bool:
    value = supplied.lower().split(";", 1)[0].strip()
    return not value or value == "application/octet-stream" or value == expected.lower()


def _locator(document_id: str, primary: DocumentType) -> SourceLocator:
    if primary == DocumentType.PDF:
        return SourceLocator(document_id, LocatorKind.PDF_PAGE, page=1)
    if primary == DocumentType.IMAGE:
        return SourceLocator(document_id, LocatorKind.IMAGE_REGION, region="full")
    if primary == DocumentType.OFFICE:
        return SourceLocator(document_id, LocatorKind.OFFICE_PART, part="document")
    if primary == DocumentType.EXCEL:
        return SourceLocator(
            document_id,
            LocatorKind.EXCEL_RANGE,
            sheet="__UNRESOLVED__",
            cell_range="__UNRESOLVED__",
        )
    return SourceLocator(document_id, LocatorKind.DOCUMENT)


def detect_document(
    *,
    document_id: str,
    filename: str,
    content: bytes,
    mime_type: str | None = None,
    policy: DetectionPolicy = DEFAULT_DETECTION_POLICY,
) -> DocumentRoutePlan:
    """Classify bytes and return a deterministic, non-mutating route plan."""
    if not isinstance(content, (bytes, bytearray, memoryview)):
        raise DocumentIntelligenceError("INVALID_CONTENT", "content must be bytes")
    raw = bytes(content)
    if len(raw) > policy.max_inspection_bytes:
        raise DocumentIntelligenceError("CONTENT_LIMIT_EXCEEDED", "content inspection limit exceeded")
    extension = _extension(filename)
    expected = policy.extensions.get(extension)
    if expected is None:
        raise DocumentIntelligenceError("UNSUPPORTED_EXTENSION", "filename extension is not allowlisted")
    expected_type, expected_mime = expected
    signature = _detected_signature(raw, extension, policy)
    if signature.primary_type != expected_type or signature.media_type.lower() != expected_mime.lower():
        raise DocumentIntelligenceError(
            "EXTENSION_CONTENT_MISMATCH", "filename extension does not match content signature"
        )
    if mime_type and not _declared_mime_matches(mime_type, expected_mime):
        raise DocumentIntelligenceError(
            "MIME_CONTENT_MISMATCH", "declared MIME type does not match filename and content"
        )
    document_type = DocumentType.MIXED if signature.has_embedded_media else signature.primary_type
    return DocumentRoutePlan(
        document_id=document_id,
        document_type=document_type,
        primary_type=signature.primary_type,
        route=document_type.value,
        requires_ocr=signature.primary_type in {DocumentType.IMAGE, DocumentType.PDF}
        or signature.has_embedded_media,
        source_locator=_locator(document_id, signature.primary_type),
    )


def pdf_locator(document_id: str, *, page: int, region: str | None = None) -> SourceLocator:
    return SourceLocator(document_id, LocatorKind.PDF_PAGE, page=page, region=region)


def image_locator(document_id: str, *, region: str | None = None) -> SourceLocator:
    return SourceLocator(document_id, LocatorKind.IMAGE_REGION, region=region or "full")


def excel_cell_locator(document_id: str, *, sheet: str, cell: str) -> SourceLocator:
    return SourceLocator(document_id, LocatorKind.EXCEL_CELL, sheet=sheet, cell=cell)


def excel_range_locator(document_id: str, *, sheet: str, cell_range: str) -> SourceLocator:
    return SourceLocator(document_id, LocatorKind.EXCEL_RANGE, sheet=sheet, cell_range=cell_range)

# Source-grounded understanding, shared by ingestion and authenticated browsing.
# It annotates existing text; it does not establish identity, ACL or a new store.
UNDERSTANDING_VERSION = '1.0'
MAX_OBSERVATIONS = 120
MAX_ANALYSIS_CHARS = 120000


def evidence(text: str, terms: list[str]) -> dict | None:
    """All terms must occur in one original line, with numeric/unit boundaries.

    Finding a metric on page 1 and its alleged value on page 8 is not evidence.
    Returned offsets always refer to the supplied, unmodified source text.
    """
    import re
    if not terms or any(not isinstance(t,str) or not t.strip() for t in terms):return None
    patterns=[]
    for term in terms:
        term=term.strip()
        edge=r'(?<![A-Za-z_.])' if term[0].isascii() and term[0].isalnum() else ''
        end=(r'(?![0-9.])' if term[-1].isdigit() else r'(?![\w.])') if term[-1].isascii() and term[-1].isalnum() else ''
        patterns.append(re.compile(edge+re.escape(term)+end,re.I))
    offset=0
    for number,line in enumerate(text.splitlines(keepends=True),1):
        if len(line)<=1600 and all(p.search(line) for p in patterns):
            return {'quote':line.rstrip('\r\n'),'start':offset,'end':offset+len(line.rstrip('\r\n')),'line':number}
        offset+=len(line)
    return None


def remap_locations(before: str, after: str, locations: list[dict]) -> list[dict]:
    """Retain parser-issued locations only when their text survives normalization."""
    out=[]
    for loc in locations[:2000]:
        start,end=loc.get('start'),loc.get('end')
        if not isinstance(start,int) or not isinstance(end,int) or not 0<=start<end<=len(before):continue
        quote='\n'.join(s.rstrip() for s in before[start:end].splitlines()).strip()
        if not quote or after.count(quote)!=1:continue
        begin=after.index(quote)
        out.append({**loc,'start':begin,'end':begin+len(quote)})
    return out


def understand(text: str, semantic: dict | None = None, locations: list[dict] | None = None, tables: list[dict] | None = None, multimodal_evidence: dict | None = None) -> dict:
    """Evidence-first technical view. No generation, unit conversion or guessed dates."""
    import re
    semantic=semantic if isinstance(semantic,dict) else {}
    original_length=len(text);text=text[:MAX_ANALYSIS_CHARS];locations=[x for x in (locations or []) if isinstance(x,dict) and isinstance(x.get('start'),int) and isinstance(x.get('end'),int)]
    sections=[];observations=[];relations=[];seen=set();offset=0;current=None
    heading=re.compile(r'^\s*(#{1,6})\s+(.+?)\s*#*\s*$|^\s*(\d+(?:\.\d+){0,4})[.)、\s]+([^\n]{2,100})$')
    numeric=re.compile(r'^\s*(?:[-*]\s*)?(?P<label>[^|:=：\n]{1,80})\s*[:=：]\s*(?P<op><=|>=|<|>|≤|≥|≈|~)?\s*(?P<value>[-+]?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?(?:\s*(?:至|to|–|~|-)\s*[-+]?\d+(?:\.\d+)?)?)(?![0-9.])\s*(?P<unit>[A-Za-zµμ°%Ω][A-Za-z0-9µμ°%Ω/²³^._-]{0,23})?(?=\s|$|[,;，；(（])')
    typed=re.compile(r'^\s*(?:[-*]\s*)?(設備|儀器|型號|設備型號|DUT|Model|Equipment|Firmware|軟體版本|韌體版本|測項|Test item|Test case|測試條件|Condition|Temperature|溫度|Band|Bandwidth|Channel|頻段|頻寬|設定|Configuration)\s*[:：=]\s*(.{1,200})$',re.I)
    def anchor(item):
        item=dict(item)
        for loc in locations:
            if loc.get('start',-1)<=item['start']<loc.get('end',-1):
                item.setdefault('location',{k:v for k,v in loc.items() if k not in {'start','end','quote'}});break
        section=next((s for s in reversed(sections) if s['evidence']['start']<=item['start']),None)
        item['section']=section['title'] if section else None
        item['section_id']=section['id'] if section else None
        return item
    def add(kind,label,value,proof,unit=None,operator=None):
        if len(observations)>=MAX_OBSERVATIONS or len(proof['quote'])>1600:return
        key=(kind,label,value,unit,proof['start'])
        if key in seen:return
        seen.add(key)
        observations.append({'id':'F'+str(len(observations)+1),'kind':kind,'label':label,'value':value,
                             'unit':unit,'operator':operator,'evidence':anchor(proof),'status':'source_quote'})
    from .multimodal_evidence import stage3c_multimodal_enabled
    mm_ranges: list[tuple[int, int]] = []
    if stage3c_multimodal_enabled() and isinstance(multimodal_evidence, dict):
        for _mi in multimodal_evidence.get('items') or []:
            _sp = _mi.get('text_span') if isinstance(_mi, dict) else None
            if isinstance(_sp, dict) and type(_sp.get('start')) is int and type(_sp.get('end')) is int:
                mm_ranges.append((_sp['start'], _sp['end']))
    def _in_mm(pos: int) -> bool:
        return any(a <= pos < b for a, b in mm_ranges)
    for number,line in enumerate(text.splitlines(keepends=True),1):
        if _in_mm(offset):
            offset+=len(line);continue
        raw=line.rstrip('\r\n');proof={'quote':raw,'start':offset,'end':offset+len(raw),'line':number}
        m=heading.match(raw)
        if m and len(sections)<100:
            title=(m.group(2) or m.group(4)).strip()
            current={'id':'S'+str(len(sections)+1),'title':title,'level':len(m.group(1)) if m.group(1) else m.group(3).count('.')+1,'evidence':anchor(proof)}
            sections.append(current)
        m=typed.match(raw)
        if m:
            label,value=m.groups();label=label.strip();value=value.strip()
            if re.search(r'型號|model|dut',label,re.I):kind='model'
            elif re.search(r'設備|儀器|equipment',label,re.I):kind='equipment'
            elif re.search(r'版本|firmware',label,re.I):kind='version'
            elif re.search(r'測項|test item|test case',label,re.I):kind='test_item'
            else:kind='condition'
            add(kind,label,value,proof)
        identifier=m is not None and kind in {'model','equipment','version','test_item'}
        m=numeric.match(raw)
        if m and not identifier and not re.fullmatch(r'(?:日期|測試日期|時間|date|test date|timestamp|time)',m['label'].strip(),re.I):
            d=m.groupdict();unit=d['unit']
            if unit and unit.casefold() in {'pass','fail','passed','failed','n/a'}:unit=None
            add('measurement',d['label'].strip(),d['value'],proof,unit,d['op'])
        if re.search(r'\b(?:PASS|FAIL|PASSED|FAILED)\b|測試結果|判定結果|測試結論',raw,re.I):add('test_result','原文結果',raw.strip(),proof)
        if re.search(r'異常|問題|現象|\berror\b|\bfailure\b|\bissue\b',raw,re.I):add('issue','問題或異常原文',raw.strip(),proof)
        if re.search(r'解決|修復|解法|workaround|\bsolution\b|\bremedy\b',raw,re.I):add('solution','處理方法原文',raw.strip(),proof)
        if re.search(r'限制|不得|僅限|\blimitation\b|\bmust not\b|\bonly\b',raw,re.I):add('limitation','限制原文',raw.strip(),proof)
        offset+=len(line)
    # Literal standard names/codes remain useful even when no model is configured
    # (including outside headlines). This is recognition, not a classification tree.
    for match in re.finditer(r'(?<![A-Za-z0-9])(?:IEEE\s+)?802\.\d+[a-z]*\b|\b3GPP\s+(?:TS|TR)\s+\d+(?:\.\d+)+|\bWi-Fi\s+\d+[a-z]*\b',text,re.I):
        proof=evidence(text,[match.group()])
        if proof:add('standard','原文技術詞',match.group(),proof)
    fields={'productNames':'equipment','modelNumbers':'model','vendorNames':'vendor','technologies':'technology','standards':'standard',
            'softwareVersions':'version','hardwareVersions':'version','testItems':'test_item','keywords':'topic','issueKeys':'issue','errorCodes':'issue'}
    for field,kind in fields.items():
        for value in (semantic.get(field) if isinstance(semantic.get(field),list) else [])[:40]:
            if not isinstance(value,str):continue
            proof=evidence(text,[value])
            if proof:add(kind,field,value,proof)
    for m in (semantic.get('measurements') if isinstance(semantic.get('measurements'),list) else [])[:40]:
        if not isinstance(m,dict):continue
        terms=[m.get('metric'),str(m.get('value'))]
        if m.get('unit'):terms.append(m['unit'])
        proof=evidence(text,terms)
        if proof and (not m.get('unit') or re.search(r'(?<![A-Za-z])'+re.escape(str(m['unit']))+r'(?![A-Za-z])',proof['quote'])):add('measurement',m['metric'],str(m['value']),proof,m.get('unit'))
    for rel in (semantic.get('relations') if isinstance(semantic.get('relations'),list) else [])[:40]:
        if not isinstance(rel,dict):continue
        terms=[rel.get(k) for k in ('source','predicate','target')]
        proof=evidence(text,terms)
        quote=rel.get('quote')
        if proof and isinstance(quote,str) and quote and quote in proof['quote']:
            relations.append({**{k:rel[k] for k in ('source','predicate','target')},'evidence':anchor(proof),'status':'quoted_relation'})
    summary=semantic.get('summary')
    properties=technical_properties(text,observations,skip_ranges=mm_ranges)
    from .document_tables import (
        table_properties, table_cells, EXTRACTION_VERSION,
        stage3b_structured_rag_enabled, structured_table_evidence, STRUCTURED_RAG_VERSION,
    )
    table_rows,table_issues=table_properties(text,tables)
    # Preserve structured rows separately as well as in the existing property
    # contract. Consumers which do not understand tables remain compatible.
    properties=(properties+table_rows)[:MAX_OBSERVATIONS]
    for row in properties:
        if original_length>len(text) or len(observations)>=MAX_OBSERVATIONS:row['entity']=None
        proof=anchor(row['evidence']);row['evidence']=proof
        for loc in locations:
            if loc.get('start',-1)<=proof['start']<loc.get('end',-1):
                proof.setdefault('location',{k:v for k,v in loc.items() if k not in {'start','end','quote'}});break
    engineering_tables={'extraction_version':EXTRACTION_VERSION,'records':table_rows,'cells':table_cells(text,tables),'issues':table_issues}
    if stage3b_structured_rag_enabled():
        se=structured_table_evidence(text,tables)
        for item in se:
            sc=item.get('source_cell') or {}
            if 'start' in sc:
                for loc in locations:
                    if loc.get('start',-1)<=sc['start']<loc.get('end',-1):
                        for lk,lv in loc.items():
                            if lk not in {'start','end','quote'} and sc.get(lk) is None:
                                sc[lk]=lv
                        break
        engineering_tables['structured_rag_version']=STRUCTURED_RAG_VERSION
        engineering_tables['structured_evidence']=se
    out={'version':UNDERSTANDING_VERSION,'sections':sections,'observations':observations,'relations':relations,'properties':properties,
         'source_locations':locations[:2000],
         'engineering_tables':engineering_tables,
         'inferences':[{'kind':'model_summary','text':str(summary)[:600],'status':'model_generated_not_source_quote'}] if summary else [],
         'coverage':{'characters':len(text),'total_characters':original_length,'truncated':original_length>len(text) or len(observations)>=MAX_OBSERVATIONS,
                     'page_locations_available':any('page' in x for x in locations)},
         'notes':['沒有原文位置的頁碼、單位、時間與因果關係保持未知。','模型摘要另列為推論，不寫入數值或作為圖譜事實。']}
    from .multimodal_evidence import stage3c_multimodal_enabled
    if stage3c_multimodal_enabled() and isinstance(multimodal_evidence,dict):
        out['multimodal']=multimodal_evidence
    return out


def technical_properties(text: str, observations: list[dict], *, skip_ranges: list[tuple[int, int]] | None = None) -> list[dict]:
    """Literal entity/property records, using the existing DI identity/context roles.

    Labels come from the source, never from a metric dictionary. Unknown scope or
    multiple identities stay unresolved, so consumers cannot guess an entity.
    """
    import re
    rows=[];offset=0;skips=skip_ranges or []
    for number,line in enumerate(text[:MAX_ANALYSIS_CHARS].splitlines(keepends=True),1):
        if any(a<=offset<b for a,b in skips):offset+=len(line);continue
        raw=line.rstrip('\r\n');match=re.fullmatch(r'\s*(?:[-*]\s*)?([^\n:=：|]{1,80})\s*[:=：]\s*(.{1,800})',raw)
        cells=[x.strip() for x in raw.strip().strip('|').split('|')]
        while cells and not cells[-1]:cells.pop()
        while cells and not cells[0]:cells.pop(0)
        if match:label,value=match[1].strip(),match[2].strip()
        elif '|' in raw and len(cells)==2 and all(cells) and not all(re.fullmatch(r'[: -]+',x) for x in cells):label,value=cells
        else:offset+=len(line);continue
        rows.append((label,value,{'quote':raw,'start':offset,'end':offset+len(raw),'line':number}));offset+=len(line)
        if len(rows)>=MAX_OBSERVATIONS:break
    roles={k:[] for k in ('equipment','model','version','condition')}
    for o in observations:
        if o.get('kind') in roles:roles[o['kind']].append(str(o['value']))
    for label,value,_ in rows:
        if label.casefold() in {'resource','entity','equipment','設備','儀器','資源','實體'}:roles['equipment'].append(value)
        elif label.casefold() in {'model','dut','型號','設備型號'}:roles['model'].append(value)
        elif label.casefold() in {'firmware','version','版本','軟體版本','韌體版本'}:roles['version'].append(value)
        elif label.casefold() in {'condition','configuration','測試條件','設定'}:roles['condition'].append(value)
    entities=list(dict.fromkeys(roles['equipment'] or roles['model']))
    entity=entities[0] if len(entities)==1 and len(rows)<MAX_OBSERVATIONS else None
    out=[]
    for label,value,proof in rows:
        if value in entities:continue
        # Recognize one literal scalar; all other technical values remain text.
        q=re.fullmatch(r'([-+]?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?)\s*([A-Za-zµμ°%Ω][A-Za-z0-9µμ°%Ω/²³^._-]{0,23})?',value)
        exact=next((o['evidence'] for o in observations if o.get('evidence',{}).get('start')==proof['start']),proof)
        out.append({'entity':entity,'attribute':label,'raw_value':value,'value':q[1] if q else value,'unit':q[2] if q else None,
                    'conditions':list(dict.fromkeys(roles['condition'])),'models':list(dict.fromkeys(roles['model'])),
                    'versions':list(dict.fromkeys(roles['version'])),'evidence':exact,'status':'source_quote'})
    return out


def chunk_understanding(analysis: dict, start: int, end: int, content: str = '') -> dict:
    """Project only this chunk's evidence, without copying a whole document view."""
    import hashlib
    compiled=analysis.get('compiled')
    et=analysis.get('engineering_tables',{})
    projected_et={**{k:v for k,v in et.items() if k not in {'records','cells','structured_evidence'}},
                  'records':[o for o in et.get('records',[]) if start<=o['evidence']['start']<o['evidence']['end']<=end],
                  'cells':[o for o in et.get('cells',[]) if start<=o['evidence']['start']<o['evidence']['end']<=end]}
    if 'structured_evidence' in et:
        projected_et['structured_evidence']=[
            o for o in et.get('structured_evidence',[])
            if isinstance(o.get('source_cell'),dict) and start<=o['source_cell'].get('start',-1)<o['source_cell'].get('end',-1)<=end
        ]
    chunk_locs=[x for x in analysis.get('source_locations',[]) if x['start']<end and x['end']>start]
    out={'version':analysis['version'],'chunk_start':start,
         'source_locations':chunk_locs,
         **({'compiled':{**compiled,'summary':[o['evidence'] for o in analysis['observations'] if start<=o['evidence']['start']<o['evidence']['end']<=end][:6], 'chunk_digest':hashlib.sha256(content.encode()).hexdigest()}} if compiled else {}),
         'observations':[o for o in analysis['observations'] if start<=o['evidence']['start']<o['evidence']['end']<=end],
         'properties':[o for o in analysis.get('properties',[]) if start<=o['evidence']['start']<o['evidence']['end']<=end],
         'engineering_tables':projected_et,
         'sections':[s for s in analysis['sections'] if start<=s['evidence']['start']<s['evidence']['end']<=end],
         'relations':[r for r in analysis['relations'] if start<=r['evidence']['start']<r['evidence']['end']<=end]}
    if isinstance(analysis.get('multimodal'),dict):
        mm=analysis['multimodal']
        chunk_pages={r['page'] for r in chunk_locs if type(r.get('page')) is int}
        projected_mm=[]
        for item in mm.get('items',[]):
            if not isinstance(item,dict):continue
            span=item.get('text_span')
            if isinstance(span,dict) and type(span.get('start')) is int and type(span.get('end')) is int:
                if span['start']<end and span['end']>start:
                    projected_mm.append(item);continue
            elif item.get('page') is not None and item.get('page') in chunk_pages:
                projected_mm.append(item);continue
            elif item.get('page') is None and start==0:
                projected_mm.append(item);continue
        out['multimodal']={'version':mm.get('version'),'items':projected_mm,'summary':mm.get('summary')}
    return out


def comparison(analyses: list[dict]) -> dict:
    """Compare explicit quotations in matching units/conditions; never rank products."""
    import json
    groups={};topics={}
    for doc in analyses:
        key=doc['document']['key'];analysis=doc['analysis']
        for fact in analysis['observations']:
            if fact['kind'] in {'model','equipment','topic','technology','standard','test_item'}:
                topics.setdefault((fact['kind'],fact['value'].casefold()),{}).setdefault(key,[]).append(fact['id'])
            if fact['kind']!='measurement':continue
            section=fact['evidence'].get('section_id')
            conditions=sorted((f['label'],f['value']) for f in analysis['observations'] if f['kind']=='condition' and f['evidence'].get('section_id')==section)
            group=(fact['label'].casefold(),fact['unit'],json.dumps(conditions,ensure_ascii=False))
            groups.setdefault(group,[]).append({'document_key':key,'fact_id':fact['id'],'value':fact['value'],'operator':fact['operator'],'evidence':fact['evidence']})
    shared=[{'kind':k[0],'term':k[1],'documents':list(v)} for k,v in topics.items() if len(v)>1]
    measures=[]
    for (label,unit,conditions),claims in groups.items():
        if len({c['document_key'] for c in claims})<2:continue
        measures.append({'metric':label,'unit':unit,'conditions':json.loads(conditions),'claims':claims,
                         'agreement':len({(c['operator'],c['value']) for c in claims})==1,
                         'comparison_status':'matching_explicit_conditions' if unit and json.loads(conditions) else 'conditions_or_unit_incomplete'})
    from .document_tables import compare_tables, stage3b_structured_rag_enabled, compare_structured_evidence
    result={'shared_knowledge':shared[:60],'measurement_comparisons':measures[:60],'engineering_comparisons':compare_tables(analyses),'inferences':[],
            'notes':['不同單位或條件分開列示，不換算、不推斷優劣或原因。','共同點與差異只使用目前已授權文件的原文證據。']}
    if stage3b_structured_rag_enabled():
        result['structured_comparisons']=compare_structured_evidence(analyses)
    return result


def compile_document(analysis: dict, source: dict, source_digest: str | None = None) -> dict:
    """Reusable extractive knowledge in the existing artifact, never a generated fact."""
    from datetime import datetime, timezone
    from .document_tables import stage3b_structured_rag_enabled, STRUCTURED_RAG_VERSION
    et=analysis.get('engineering_tables') or {}
    extra={}
    if stage3b_structured_rag_enabled() and isinstance(et.get('structured_evidence'),list):
        sv={**source,'source_digest':source_digest}
        for item in et['structured_evidence']:
            if isinstance(item,dict):
                item['source_version']=dict(sv)
        extra['structured_schema']=STRUCTURED_RAG_VERSION
    from .multimodal_evidence import stage3c_multimodal_enabled, STAGE3C_MULTIMODAL_VERSION
    mm=analysis.get('multimodal')
    if stage3c_multimodal_enabled() and isinstance(mm,dict) and isinstance(mm.get('items'),list):
        sv={**source,'source_digest':source_digest}
        for item in mm['items']:
            if isinstance(item,dict):
                item['source_version']=dict(sv)
        extra['multimodal_schema']=STAGE3C_MULTIMODAL_VERSION
    return {'processing_version':'km-compile-1','generated_at':datetime.now(timezone.utc).isoformat(),
            'source':source,'source_dependencies':[source],'source_digest':source_digest,
            'summary_kind':'extractive_source_quotes','property_schema':'km-property-1',
            'extraction_version':et.get('extraction_version'),
            **extra,
            'summary':[o['evidence'] for o in analysis['observations'][:6]],
            'topics':list(dict.fromkeys(s['title'] for s in analysis['sections']))[:20]}


def compiled_chunk(annotation: dict, content: str, source: dict) -> list[dict] | None:
    """Return only quotes backed by this exact chunk and approved source/version."""
    import hashlib
    compiled=annotation.get('compiled') or {}
    if (compiled.get('processing_version')!='km-compile-1' or compiled.get('source')!=source
        or compiled.get('source_dependencies')!=[source]
        or compiled.get('chunk_digest')!=hashlib.sha256(content.encode()).hexdigest()):return None
    return [o for o in annotation.get('observations',[]) if isinstance(o,dict)
            and isinstance(o.get('evidence'),dict) and o['evidence'].get('quote')
            and o['evidence']['quote'] in content][:MAX_OBSERVATIONS]


def compiled_properties(annotation: dict, content: str, source: dict) -> list[dict] | None:
    """Additive compile-1 projection; old artifacts safely use the bounded fallback."""
    if compiled_chunk(annotation,content,source) is None:return None
    if (annotation.get('compiled') or {}).get('property_schema')!='km-property-1':return None
    start=annotation.get('chunk_start')
    if type(start) is not int:return None
    rows=annotation.get('properties')
    if not isinstance(rows,list) or len(rows)>MAX_OBSERVATIONS:return None
    out=[]
    for row in rows:
        if not isinstance(row,dict) or row.get('status')!='source_quote':return None
        if not all(isinstance(row.get(k),str) for k in ('attribute','raw_value','value')):return None
        if row.get('entity') is not None and not isinstance(row['entity'],str):return None
        if row.get('unit') is not None and not isinstance(row['unit'],str):return None
        if 'aliases' in row:
            from .document_tables import aliases
            if row['aliases']!=[a for a in aliases(row['attribute']) if a!=row.get('unit')]:return None
        if not all(isinstance(row.get(k),list) and all(isinstance(v,str) for v in row[k]) for k in ('conditions','models','versions')):return None
        proof=row.get('evidence')
        if not isinstance(proof,dict):return None
        a,b=proof.get('start'),proof.get('end')
        if type(a) is not int or type(b) is not int or not 0<=a-start<b-start<=len(content):return None
        if content[a-start:b-start]!=proof.get('quote') or not row['raw_value'] or row['raw_value'] not in proof['quote']:return None
        if not row['attribute'] or row['attribute'] not in proof['quote']:return None
        out.append(row)
    return out


def compiled_structured_evidence(annotation: dict, content: str, source: dict, *, include_unresolved: bool = False, allow_stage3d_trial: bool = False) -> list[dict] | None:
    """Validated Stage 3B structured evidence projection; fail-closed on source, digest, or quote mismatch."""
    from .document_tables import stage3b_structured_rag_enabled, STRUCTURED_RAG_VERSION
    if not (stage3b_structured_rag_enabled() or allow_stage3d_trial):
        return None
    if compiled_chunk(annotation, content, source) is None:
        return None
    compiled = annotation.get('compiled') or {}
    if compiled.get('structured_schema') != STRUCTURED_RAG_VERSION:
        return None
    start = annotation.get('chunk_start')
    if type(start) is not int:
        return None
    et = annotation.get('engineering_tables') or {}
    items = et.get('structured_evidence')
    if not isinstance(items, list) or len(items) > MAX_OBSERVATIONS:
        return None
    out = []
    for item in items:
        if not isinstance(item, dict):
            return None
        status = item.get('status')
        if status not in {'resolved', 'unresolved'}:
            return None
        sv = item.get('source_version')
        if not isinstance(sv, dict):
            return None
        if any(sv.get(k) != v for k, v in source.items()):
            return None
        sc = item.get('source_cell')
        if not isinstance(sc, dict):
            return None
        a, b = sc.get('start'), sc.get('end')
        if type(a) is not int or type(b) is not int or not 0 <= a - start < b - start <= len(content):
            return None
        if content[a - start:b - start] != sc.get('quote'):
            return None
        if status == 'resolved':
            if not isinstance(item.get('metric'), str) or not item['metric']:
                return None
            if not isinstance(item.get('value'), str) or not isinstance(item.get('unit'), str) or not item['unit']:
                return None
            if not isinstance(item.get('raw_value'), str) or item['raw_value'] not in sc['quote']:
                return None
        if status == 'resolved' or include_unresolved:
            out.append(item)
    return out


def compiled_multimodal_evidence(annotation: dict, content: str, source: dict, *, include_unresolved: bool = False, allow_stage3d_trial: bool = False) -> list[dict] | None:
    """Validated Stage 3C multimodal evidence projection; fail-closed on source, digest, or tier tampering."""
    from .multimodal_evidence import (
        stage3c_multimodal_enabled,
        STAGE3C_MULTIMODAL_VERSION,
        ALLOWED_MULTIMODAL_EVIDENCE_TYPES,
        ALLOWED_VERIFICATION_STATUSES,
        EVIDENCE_TIER_UNRESOLVED,
    )
    if not (stage3c_multimodal_enabled() or allow_stage3d_trial):
        return None
    if compiled_chunk(annotation, content, source) is None:
        return None
    compiled = annotation.get('compiled') or {}
    if compiled.get('multimodal_schema') != STAGE3C_MULTIMODAL_VERSION:
        return None
    mm = annotation.get('multimodal')
    if not isinstance(mm, dict) or mm.get('version') != STAGE3C_MULTIMODAL_VERSION:
        return None
    items = mm.get('items')
    if not isinstance(items, list) or len(items) > MAX_OBSERVATIONS:
        return None
    out = []
    for item in items:
        if not isinstance(item, dict):
            return None
        ev_type = item.get('evidence_type')
        ver_status = item.get('verification_status')
        if ev_type not in ALLOWED_MULTIMODAL_EVIDENCE_TYPES or ver_status not in ALLOWED_VERIFICATION_STATUSES:
            return None
        # Strict safety invariant: multimodal records can NEVER be marked formal measurement or PASS/FAIL eligible
        if item.get('formal_measurement_eligible') is not False or item.get('pass_fail_eligible') is not False:
            return None
        sv = item.get('source_version')
        if not isinstance(sv, dict) or any(sv.get(k) != v for k, v in source.items()):
            return None
        if not isinstance(item.get('image_id'), str) or not item['image_id']:
            return None
        if not isinstance(item.get('asset_locator'), dict):
            return None
        if ev_type != EVIDENCE_TIER_UNRESOLVED or include_unresolved:
            out.append(item)
    return out
