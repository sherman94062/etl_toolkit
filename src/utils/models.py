"""
Data models and dataclasses for the ETL toolkit
"""

from dataclasses import dataclass, field
from typing import Optional, List, Dict, Any
from enum import Enum
from datetime import datetime
import json


class Severity(Enum):
    """Issue severity levels"""
    CRITICAL = "CRITICAL"  # Blocks import, must fix
    HIGH = "HIGH"          # Causes data quality issues
    MEDIUM = "MEDIUM"      # Should fix, but won't block
    LOW = "LOW"            # Suggestion/enhancement
    INFO = "INFO"          # Informational only


class IssueType(Enum):
    """Types of data quality issues"""
    # Ingestion issues
    MISSING_REQUIRED_FIELD = "MISSING_REQUIRED_FIELD"
    INVALID_DATA_TYPE = "INVALID_DATA_TYPE"
    ENCODING_ERROR = "ENCODING_ERROR"

    # Standardization issues
    NON_STANDARD_MAKE = "NON_STANDARD_MAKE"
    NON_STANDARD_MODEL = "NON_STANDARD_MODEL"
    INVALID_YEAR = "INVALID_YEAR"
    UNPARSEABLE_ENGINE = "UNPARSEABLE_ENGINE"

    # Mapping issues
    NO_VCDB_MATCH = "NO_VCDB_MATCH"
    MULTIPLE_VCDB_MATCHES = "MULTIPLE_VCDB_MATCHES"
    NO_PCDB_MATCH = "NO_PCDB_MATCH"
    INVALID_PART_TYPE = "INVALID_PART_TYPE"

    # Validation issues
    DUPLICATE_APPLICATION = "DUPLICATE_APPLICATION"
    OVERLAPPING_APPLICATION = "OVERLAPPING_APPLICATION"
    INVALID_QUALIFIER = "INVALID_QUALIFIER"
    MISSING_QUALIFIER = "MISSING_QUALIFIER"
    INVALID_BASEVEHICLE = "INVALID_BASEVEHICLE"

    # General
    CUSTOM = "CUSTOM"


@dataclass
class ValidationIssue:
    """Represents a single data validation issue"""
    row_number: int
    part_number: str
    issue_type: IssueType
    severity: Severity
    field: str
    description: str
    original_value: Optional[str] = None
    suggested_fix: Optional[str] = None
    auto_fixable: bool = False
    fixed: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return {
            'row_number': self.row_number,
            'part_number': self.part_number,
            'issue_type': self.issue_type.value,
            'severity': self.severity.value,
            'field': self.field,
            'description': self.description,
            'original_value': self.original_value,
            'suggested_fix': self.suggested_fix,
            'auto_fixable': self.auto_fixable,
            'fixed': self.fixed
        }


@dataclass
class DataQualityReport:
    """Overall data quality assessment"""
    total_records: int = 0
    clean_records: int = 0
    records_with_issues: int = 0
    issues: List[ValidationIssue] = field(default_factory=list)
    timestamp: datetime = field(default_factory=datetime.now)

    @property
    def quality_score(self) -> float:
        if self.total_records == 0:
            return 0.0
        return (self.clean_records / self.total_records) * 100

    def summary(self) -> Dict[str, Any]:
        issue_counts = {}
        for issue in self.issues:
            severity = issue.severity.value
            issue_counts[severity] = issue_counts.get(severity, 0) + 1

        return {
            'timestamp': self.timestamp.isoformat(),
            'total_records': self.total_records,
            'clean_records': self.clean_records,
            'records_with_issues': self.records_with_issues,
            'quality_score': f"{self.quality_score:.1f}%",
            'issue_counts': issue_counts,
            'auto_fixable_count': len([i for i in self.issues if i.auto_fixable]),
            'total_issues': len(self.issues)
        }

    def add_issue(self, issue: ValidationIssue):
        self.issues.append(issue)

    def get_issues_by_severity(self, severity: Severity) -> List[ValidationIssue]:
        return [i for i in self.issues if i.severity == severity]

    def get_issues_by_type(self, issue_type: IssueType) -> List[ValidationIssue]:
        return [i for i in self.issues if i.issue_type == issue_type]


@dataclass
class SheetInfo:
    """Information about an Excel sheet"""
    name: str
    row_count: int
    column_count: int
    columns: List[str]
    sample_data: List[Dict[str, Any]] = field(default_factory=list)
    detected_purpose: Optional[str] = None  # e.g., "applications", "products", "pricing"


@dataclass
class FileAssessment:
    """Assessment of an incoming customer file"""
    file_path: str
    file_size_mb: float
    sheet_count: int
    total_rows: int
    sheets: List[SheetInfo] = field(default_factory=list)
    quality_report: Optional[DataQualityReport] = None
    recommendations: List[str] = field(default_factory=list)
    estimated_processing_time: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            'file_path': self.file_path,
            'file_size_mb': f"{self.file_size_mb:.2f} MB",
            'sheet_count': self.sheet_count,
            'total_rows': self.total_rows,
            'sheets': [
                {
                    'name': s.name,
                    'rows': s.row_count,
                    'columns': s.column_count,
                    'column_names': s.columns,
                    'detected_purpose': s.detected_purpose
                }
                for s in self.sheets
            ],
            'recommendations': self.recommendations,
            'estimated_processing_time': self.estimated_processing_time
        }


@dataclass
class MappingResult:
    """Result of a VCdb/PCdb mapping operation"""
    original_value: str
    mapped_id: Optional[str] = None
    mapped_name: Optional[str] = None
    confidence: float = 0.0  # 0-1 confidence score
    match_type: str = "none"  # exact, fuzzy, manual, none
    alternatives: List[Dict[str, Any]] = field(default_factory=list)
    needs_review: bool = False


@dataclass
class ProcessingStats:
    """Statistics for a processing run"""
    start_time: datetime = field(default_factory=datetime.now)
    end_time: Optional[datetime] = None
    input_records: int = 0
    output_records: int = 0
    records_expanded: int = 0  # e.g., year ranges expanded
    records_merged: int = 0
    auto_fixed: int = 0
    manual_review_needed: int = 0

    @property
    def duration_seconds(self) -> float:
        if self.end_time is None:
            return 0.0
        return (self.end_time - self.start_time).total_seconds()

    def finish(self):
        self.end_time = datetime.now()
