"""
File Assessment Module
======================

Automatically assess incoming customer files for data quality issues,
structure, and processing requirements.
"""

import pandas as pd
from pathlib import Path
from typing import Dict, List, Optional, Any, Tuple
import re
from collections import Counter

from ..utils.models import (
    FileAssessment, SheetInfo, DataQualityReport,
    ValidationIssue, Severity, IssueType
)
from ..utils.logging_config import get_logger

logger = get_logger(__name__)


class FileAssessor:
    """
    Assess incoming customer data files

    This replaces the manual "open in Excel and look around" step
    with automated analysis and reporting.
    """

    # Common column name patterns for automotive data
    COLUMN_PATTERNS = {
        'part_number': [
            r'part\s*(?:number|no|#|num)',
            r'sku', r'item\s*(?:number|no|#)',
            r'product\s*(?:code|id|number)'
        ],
        'make': [r'make', r'manufacturer', r'brand', r'oem'],
        'model': [r'model', r'vehicle\s*model'],
        'year': [r'year', r'model\s*year', r'yr'],
        'engine': [r'engine', r'motor', r'displacement', r'liter'],
        'description': [r'desc(?:ription)?', r'title', r'name', r'product\s*name'],
        'notes': [r'note', r'comment', r'remark', r'qualifier'],
        'quantity': [r'qty', r'quantity', r'count'],
        'price': [r'price', r'cost', r'msrp', r'list']
    }

    # Patterns for detecting sheet purposes
    SHEET_PURPOSE_PATTERNS = {
        'applications': ['application', 'fitment', 'vehicle', 'aces'],
        'products': ['product', 'part', 'item', 'catalog', 'pies'],
        'pricing': ['price', 'cost', 'msrp'],
        'attributes': ['attribute', 'spec', 'specification'],
        'images': ['image', 'photo', 'asset', 'media'],
        'interchange': ['interchange', 'cross', 'reference', 'xref']
    }

    def __init__(self):
        self.assessment: Optional[FileAssessment] = None

    def assess_file(self, file_path: str) -> FileAssessment:
        """
        Perform comprehensive assessment of a customer data file

        Args:
            file_path: Path to Excel file

        Returns:
            FileAssessment with detailed analysis
        """
        path = Path(file_path)
        if not path.exists():
            raise FileNotFoundError(f"File not found: {file_path}")

        logger.info(f"Assessing file: {path.name}")

        # Get file metadata
        file_size_mb = path.stat().st_size / (1024 * 1024)

        # Load Excel file to get sheet info
        xl = pd.ExcelFile(file_path)
        sheets = []
        total_rows = 0

        for sheet_name in xl.sheet_names:
            logger.info(f"  Analyzing sheet: {sheet_name}")
            df = pd.read_excel(xl, sheet_name=sheet_name, nrows=1000)  # Sample first 1000 rows

            # Get full row count
            df_full = pd.read_excel(xl, sheet_name=sheet_name, usecols=[0])
            row_count = len(df_full)
            total_rows += row_count

            sheet_info = SheetInfo(
                name=sheet_name,
                row_count=row_count,
                column_count=len(df.columns),
                columns=list(df.columns),
                sample_data=df.head(5).to_dict('records'),
                detected_purpose=self._detect_sheet_purpose(sheet_name, list(df.columns))
            )
            sheets.append(sheet_info)

        # Create assessment
        self.assessment = FileAssessment(
            file_path=str(path),
            file_size_mb=file_size_mb,
            sheet_count=len(sheets),
            total_rows=total_rows,
            sheets=sheets
        )

        # Generate recommendations
        self._generate_recommendations()

        # Estimate processing time
        self._estimate_processing_time()

        logger.info(f"Assessment complete: {total_rows} total rows across {len(sheets)} sheets")
        return self.assessment

    def assess_dataframe(self, df: pd.DataFrame, sheet_name: str = "Data") -> DataQualityReport:
        """
        Assess data quality of a specific DataFrame

        Args:
            df: DataFrame to assess
            sheet_name: Name for logging purposes

        Returns:
            DataQualityReport with detailed issues
        """
        logger.info(f"Assessing data quality for: {sheet_name}")

        report = DataQualityReport(total_records=len(df))
        rows_with_issues = set()

        # Identify columns
        column_mapping = self._identify_columns(df)
        logger.info(f"  Identified columns: {column_mapping}")

        # Check for required fields
        issues = self._check_required_fields(df, column_mapping)
        for issue in issues:
            report.add_issue(issue)
            rows_with_issues.add(issue.row_number)

        # Check data quality per column type
        if 'part_number' in column_mapping:
            issues = self._check_part_numbers(df, column_mapping['part_number'])
            for issue in issues:
                report.add_issue(issue)
                rows_with_issues.add(issue.row_number)

        if 'year' in column_mapping:
            issues = self._check_years(df, column_mapping['year'])
            for issue in issues:
                report.add_issue(issue)
                rows_with_issues.add(issue.row_number)

        if 'make' in column_mapping:
            issues = self._check_makes(df, column_mapping['make'])
            for issue in issues:
                report.add_issue(issue)
                rows_with_issues.add(issue.row_number)

        # Calculate clean records
        report.records_with_issues = len(rows_with_issues)
        report.clean_records = report.total_records - report.records_with_issues

        logger.info(f"  Quality score: {report.quality_score:.1f}%")
        logger.info(f"  Total issues: {len(report.issues)}")

        return report

    def _detect_sheet_purpose(self, sheet_name: str, columns: List[str]) -> Optional[str]:
        """Detect the purpose of a sheet based on name and columns"""
        sheet_lower = sheet_name.lower()
        cols_lower = ' '.join([str(c).lower() for c in columns])

        for purpose, patterns in self.SHEET_PURPOSE_PATTERNS.items():
            for pattern in patterns:
                if pattern in sheet_lower or pattern in cols_lower:
                    return purpose

        return None

    def _identify_columns(self, df: pd.DataFrame) -> Dict[str, str]:
        """
        Identify which columns contain which data types

        Returns: Dict mapping data type to actual column name
        """
        mapping = {}
        cols_lower = {str(c).lower(): c for c in df.columns}

        for data_type, patterns in self.COLUMN_PATTERNS.items():
            for pattern in patterns:
                for col_lower, col_original in cols_lower.items():
                    if re.search(pattern, col_lower, re.IGNORECASE):
                        mapping[data_type] = col_original
                        break
                if data_type in mapping:
                    break

        return mapping

    def _check_required_fields(
        self, df: pd.DataFrame, column_mapping: Dict[str, str]
    ) -> List[ValidationIssue]:
        """Check for missing required fields"""
        issues = []
        required = ['part_number']  # Minimum required

        for field in required:
            if field not in column_mapping:
                issues.append(ValidationIssue(
                    row_number=0,
                    part_number="N/A",
                    issue_type=IssueType.MISSING_REQUIRED_FIELD,
                    severity=Severity.CRITICAL,
                    field=field,
                    description=f"Could not identify '{field}' column in data"
                ))
                continue

            col_name = column_mapping[field]
            missing_mask = df[col_name].isna() | (df[col_name].astype(str).str.strip() == '')

            for idx in df[missing_mask].index:
                issues.append(ValidationIssue(
                    row_number=idx + 2,  # +2 for header row and 0-indexing
                    part_number="MISSING",
                    issue_type=IssueType.MISSING_REQUIRED_FIELD,
                    severity=Severity.CRITICAL,
                    field=col_name,
                    description=f"Missing required field: {col_name}",
                    auto_fixable=False
                ))

        return issues

    def _check_part_numbers(self, df: pd.DataFrame, col_name: str) -> List[ValidationIssue]:
        """Check part number format and duplicates"""
        issues = []

        # Check for duplicates
        duplicates = df[df[col_name].duplicated(keep=False)]
        dup_counts = duplicates[col_name].value_counts()

        for part_num, count in dup_counts.items():
            if count > 1:
                dup_rows = df[df[col_name] == part_num].index.tolist()
                issues.append(ValidationIssue(
                    row_number=dup_rows[0] + 2,
                    part_number=str(part_num),
                    issue_type=IssueType.DUPLICATE_APPLICATION,
                    severity=Severity.MEDIUM,
                    field=col_name,
                    description=f"Part number appears {count} times (rows: {[r+2 for r in dup_rows]})",
                    auto_fixable=False
                ))

        # Check for invalid characters
        for idx, row in df.iterrows():
            part_num = str(row[col_name])
            if re.search(r'[<>"\'\\/]', part_num):
                issues.append(ValidationIssue(
                    row_number=idx + 2,
                    part_number=part_num,
                    issue_type=IssueType.INVALID_DATA_TYPE,
                    severity=Severity.HIGH,
                    field=col_name,
                    description="Part number contains invalid characters",
                    original_value=part_num,
                    suggested_fix=re.sub(r'[<>"\'\\/]', '', part_num),
                    auto_fixable=True
                ))

        return issues

    def _check_years(self, df: pd.DataFrame, col_name: str) -> List[ValidationIssue]:
        """Check year values for validity"""
        issues = []

        for idx, row in df.iterrows():
            year_val = row[col_name]
            if pd.isna(year_val):
                continue

            year_str = str(year_val).strip()
            part_num = str(row.get(df.columns[0], 'UNKNOWN'))

            # Check for year ranges (valid, just noting)
            if '-' in year_str:
                continue  # Year ranges are handled in cleansing

            # Try to parse as integer
            try:
                year_int = int(float(year_str))
                if year_int < 1900 or year_int > 2030:
                    issues.append(ValidationIssue(
                        row_number=idx + 2,
                        part_number=part_num,
                        issue_type=IssueType.INVALID_YEAR,
                        severity=Severity.HIGH,
                        field=col_name,
                        description=f"Year {year_int} is outside valid range (1900-2030)",
                        original_value=year_str,
                        auto_fixable=False
                    ))
            except ValueError:
                issues.append(ValidationIssue(
                    row_number=idx + 2,
                    part_number=part_num,
                    issue_type=IssueType.INVALID_YEAR,
                    severity=Severity.HIGH,
                    field=col_name,
                    description=f"Cannot parse year value: '{year_str}'",
                    original_value=year_str,
                    auto_fixable=False
                ))

        return issues

    def _check_makes(self, df: pd.DataFrame, col_name: str) -> List[ValidationIssue]:
        """Check make names for standardization needs"""
        issues = []

        # Common non-standard make names
        non_standard_patterns = {
            r'\bchevy\b': ('Chevy', 'CHEVROLET'),
            r'\bchev\b': ('Chev', 'CHEVROLET'),
            r'\bmerc\b': ('Merc', 'MERCURY'),
            r'\bvw\b': ('VW', 'VOLKSWAGEN'),
            r'\bbmw\b': ('BMW', 'BMW'),  # OK as-is
        }

        make_counts = Counter()
        for idx, row in df.iterrows():
            make_val = row[col_name]
            if pd.isna(make_val):
                continue

            make_str = str(make_val).strip()
            make_counts[make_str] += 1

            for pattern, (original, standard) in non_standard_patterns.items():
                if re.search(pattern, make_str, re.IGNORECASE) and make_str.upper() != standard:
                    part_num = str(row.get(df.columns[0], 'UNKNOWN'))
                    issues.append(ValidationIssue(
                        row_number=idx + 2,
                        part_number=part_num,
                        issue_type=IssueType.NON_STANDARD_MAKE,
                        severity=Severity.MEDIUM,
                        field=col_name,
                        description=f"Non-standard make name: '{make_str}'",
                        original_value=make_str,
                        suggested_fix=standard,
                        auto_fixable=True
                    ))
                    break

        # Log make distribution for reference
        logger.info(f"  Make distribution (top 10): {make_counts.most_common(10)}")

        return issues

    def _generate_recommendations(self):
        """Generate processing recommendations based on assessment"""
        if not self.assessment:
            return

        recs = []

        # File size recommendations
        if self.assessment.file_size_mb > 50:
            recs.append("Large file detected - consider processing in batches")

        # Sheet-specific recommendations
        app_sheets = [s for s in self.assessment.sheets if s.detected_purpose == 'applications']
        if app_sheets:
            for sheet in app_sheets:
                if 'BaseVehicleID' not in sheet.columns and 'BaseVehicle' not in sheet.columns:
                    recs.append(f"Sheet '{sheet.name}': No BaseVehicleID column - VCdb mapping required")

                year_cols = [c for c in sheet.columns if 'year' in str(c).lower()]
                if year_cols:
                    recs.append(f"Sheet '{sheet.name}': Year column found - check for year ranges to expand")

        # Missing standard columns
        for sheet in self.assessment.sheets:
            if sheet.detected_purpose == 'applications':
                required_cols = ['part_number', 'make', 'model', 'year']
                missing = []
                cols_lower = [str(c).lower() for c in sheet.columns]
                for req in required_cols:
                    if not any(req in c for c in cols_lower):
                        missing.append(req)
                if missing:
                    recs.append(f"Sheet '{sheet.name}': Missing columns: {', '.join(missing)}")

        self.assessment.recommendations = recs

    def _estimate_processing_time(self):
        """Estimate processing time based on data volume"""
        if not self.assessment:
            return

        rows = self.assessment.total_rows

        # Rough estimates (would be calibrated based on actual performance)
        # Assuming modern hardware, ~1000 rows/minute for full processing
        minutes = rows / 1000

        if minutes < 5:
            estimate = "< 5 minutes"
        elif minutes < 30:
            estimate = f"~{int(minutes)} minutes"
        elif minutes < 60:
            estimate = f"~{int(minutes)} minutes (consider batch processing)"
        else:
            hours = minutes / 60
            estimate = f"~{hours:.1f} hours (batch processing recommended)"

        self.assessment.estimated_processing_time = estimate


def generate_assessment_report(assessment: FileAssessment, output_path: str):
    """
    Generate a markdown report from file assessment

    Args:
        assessment: FileAssessment to report on
        output_path: Path for output markdown file
    """
    report = f"""# Data File Assessment Report

**File:** {Path(assessment.file_path).name}
**Size:** {assessment.file_size_mb:.2f} MB
**Generated:** {pd.Timestamp.now().strftime('%Y-%m-%d %H:%M:%S')}

---

## Overview

| Metric | Value |
|--------|-------|
| Total Sheets | {assessment.sheet_count} |
| Total Rows | {assessment.total_rows:,} |
| Estimated Processing Time | {assessment.estimated_processing_time} |

---

## Sheet Analysis

"""

    for sheet in assessment.sheets:
        report += f"""### {sheet.name}

- **Rows:** {sheet.row_count:,}
- **Columns:** {sheet.column_count}
- **Detected Purpose:** {sheet.detected_purpose or 'Unknown'}
- **Columns:** {', '.join(sheet.columns[:10])}{'...' if len(sheet.columns) > 10 else ''}

"""

    if assessment.recommendations:
        report += """---

## Recommendations

"""
        for i, rec in enumerate(assessment.recommendations, 1):
            report += f"{i}. {rec}\n"

    if assessment.quality_report:
        report += f"""
---

## Data Quality Summary

| Metric | Value |
|--------|-------|
| Quality Score | {assessment.quality_report.quality_score:.1f}% |
| Clean Records | {assessment.quality_report.clean_records:,} |
| Records with Issues | {assessment.quality_report.records_with_issues:,} |
| Total Issues | {len(assessment.quality_report.issues):,} |

### Issues by Severity

"""
        summary = assessment.quality_report.summary()
        for severity, count in summary.get('issue_counts', {}).items():
            report += f"- **{severity}:** {count}\n"

    with open(output_path, 'w') as f:
        f.write(report)

    logger.info(f"Assessment report saved to: {output_path}")
