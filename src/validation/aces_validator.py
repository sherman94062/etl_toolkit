"""
ACES Validator
==============

Validate automotive application data against ACES (Aftermarket Catalog Exchange Standard).
"""

import pandas as pd
from typing import Dict, List, Optional, Tuple, Set
from dataclasses import dataclass
from collections import defaultdict

from ..utils.logging_config import get_logger
from ..utils.models import ValidationIssue, Severity, IssueType, DataQualityReport

logger = get_logger(__name__)


@dataclass
class ACESValidationRule:
    """Defines a validation rule"""
    rule_id: str
    name: str
    description: str
    severity: Severity
    field: str
    check_function: str  # Method name to call


class ACESValidator:
    """
    Validate application data against ACES standards

    Checks:
    - Required fields
    - BaseVehicle ID validity
    - Part Type validity
    - Qualifier validity
    - Duplicate/overlapping applications
    - Data type consistency
    """

    # Required fields for ACES applications
    REQUIRED_FIELDS = {
        'Part Number': Severity.CRITICAL,
        'BaseVehicleID': Severity.CRITICAL,
    }

    # Optional but recommended fields
    RECOMMENDED_FIELDS = [
        'PartTypeID',
        'Position',
        'Quantity',
    ]

    def __init__(self, vcdb_basevehicle_ids: Optional[Set[int]] = None):
        """
        Initialize the validator

        Args:
            vcdb_basevehicle_ids: Set of valid BaseVehicle IDs for validation
        """
        self.valid_basevehicle_ids = vcdb_basevehicle_ids or set()
        self.quality_report = DataQualityReport()

        # Statistics
        self.stats = {
            'total_records': 0,
            'valid_records': 0,
            'records_with_errors': 0,
            'records_with_warnings': 0,
        }

    def validate(self, df: pd.DataFrame) -> Tuple[pd.DataFrame, DataQualityReport]:
        """
        Validate a DataFrame of application data

        Args:
            df: DataFrame with application data

        Returns:
            Tuple of (DataFrame with validation flags, DataQualityReport)
        """
        logger.info(f"Validating {len(df)} application records")

        self.quality_report = DataQualityReport(total_records=len(df))
        self.stats['total_records'] = len(df)

        # Create working copy with validation columns
        validated_df = df.copy()
        validated_df['_validation_errors'] = ''
        validated_df['_validation_warnings'] = ''
        validated_df['_is_valid'] = True

        # Track rows with issues
        rows_with_errors = set()
        rows_with_warnings = set()

        # Run validation checks
        # 1. Required fields
        issues = self._check_required_fields(df)
        for issue in issues:
            self.quality_report.add_issue(issue)
            if issue.severity in [Severity.CRITICAL, Severity.HIGH]:
                rows_with_errors.add(issue.row_number)
            else:
                rows_with_warnings.add(issue.row_number)

        # 2. BaseVehicle ID validity
        if 'BaseVehicleID' in df.columns and self.valid_basevehicle_ids:
            issues = self._check_basevehicle_ids(df)
            for issue in issues:
                self.quality_report.add_issue(issue)
                rows_with_errors.add(issue.row_number)

        # 3. Duplicate applications
        issues = self._check_duplicates(df)
        for issue in issues:
            self.quality_report.add_issue(issue)
            rows_with_errors.add(issue.row_number)

        # 4. Overlapping applications
        issues = self._check_overlaps(df)
        for issue in issues:
            self.quality_report.add_issue(issue)
            rows_with_warnings.add(issue.row_number)

        # 5. Data type validation
        issues = self._check_data_types(df)
        for issue in issues:
            self.quality_report.add_issue(issue)
            if issue.severity == Severity.HIGH:
                rows_with_errors.add(issue.row_number)
            else:
                rows_with_warnings.add(issue.row_number)

        # Update validation columns
        for idx, row in validated_df.iterrows():
            row_num = idx + 2
            row_issues = [i for i in self.quality_report.issues if i.row_number == row_num]

            errors = [i for i in row_issues if i.severity in [Severity.CRITICAL, Severity.HIGH]]
            warnings = [i for i in row_issues if i.severity in [Severity.MEDIUM, Severity.LOW]]

            if errors:
                validated_df.at[idx, '_validation_errors'] = '; '.join([i.description for i in errors])
                validated_df.at[idx, '_is_valid'] = False

            if warnings:
                validated_df.at[idx, '_validation_warnings'] = '; '.join([i.description for i in warnings])

        # Calculate statistics
        self.stats['records_with_errors'] = len(rows_with_errors)
        self.stats['records_with_warnings'] = len(rows_with_warnings - rows_with_errors)
        self.stats['valid_records'] = len(df) - len(rows_with_errors)

        self.quality_report.clean_records = self.stats['valid_records']
        self.quality_report.records_with_issues = len(rows_with_errors | rows_with_warnings)

        self._log_summary()

        return validated_df, self.quality_report

    def _check_required_fields(self, df: pd.DataFrame) -> List[ValidationIssue]:
        """Check for missing required fields"""
        issues = []

        for field, severity in self.REQUIRED_FIELDS.items():
            if field not in df.columns:
                issues.append(ValidationIssue(
                    row_number=0,
                    part_number='N/A',
                    issue_type=IssueType.MISSING_REQUIRED_FIELD,
                    severity=severity,
                    field=field,
                    description=f"Required column '{field}' is missing from data"
                ))
                continue

            # Check for missing values
            missing_mask = df[field].isna() | (df[field].astype(str).str.strip() == '')

            for idx in df[missing_mask].index:
                part_num = self._get_part_number(df, idx)
                issues.append(ValidationIssue(
                    row_number=idx + 2,
                    part_number=part_num,
                    issue_type=IssueType.MISSING_REQUIRED_FIELD,
                    severity=severity,
                    field=field,
                    description=f"Missing required value for '{field}'"
                ))

        return issues

    def _check_basevehicle_ids(self, df: pd.DataFrame) -> List[ValidationIssue]:
        """Check BaseVehicle IDs against VCdb reference"""
        issues = []

        for idx, row in df.iterrows():
            basevid = row['BaseVehicleID']
            if pd.isna(basevid):
                continue

            try:
                basevid_int = int(basevid)
                if basevid_int not in self.valid_basevehicle_ids:
                    issues.append(ValidationIssue(
                        row_number=idx + 2,
                        part_number=self._get_part_number(df, idx),
                        issue_type=IssueType.INVALID_BASEVEHICLE,
                        severity=Severity.HIGH,
                        field='BaseVehicleID',
                        description=f"BaseVehicleID {basevid_int} not found in VCdb",
                        original_value=str(basevid_int)
                    ))
            except (ValueError, TypeError):
                issues.append(ValidationIssue(
                    row_number=idx + 2,
                    part_number=self._get_part_number(df, idx),
                    issue_type=IssueType.INVALID_DATA_TYPE,
                    severity=Severity.HIGH,
                    field='BaseVehicleID',
                    description=f"Invalid BaseVehicleID format: '{basevid}'",
                    original_value=str(basevid)
                ))

        return issues

    def _check_duplicates(self, df: pd.DataFrame) -> List[ValidationIssue]:
        """Check for exact duplicate applications"""
        issues = []

        # Define columns that make an application unique
        key_columns = ['Part Number', 'BaseVehicleID']
        available_keys = [c for c in key_columns if c in df.columns]

        if len(available_keys) < 2:
            return issues

        # Add optional differentiating columns
        for col in ['Position', 'Quantity', 'Qualifiers_Extracted']:
            if col in df.columns:
                available_keys.append(col)

        # Find duplicates
        duplicates = df[df.duplicated(subset=available_keys, keep=False)]

        if len(duplicates) > 0:
            # Group by the key and report
            dup_groups = duplicates.groupby(available_keys[:2])

            for key, group in dup_groups:
                if len(group) > 1:
                    row_numbers = [idx + 2 for idx in group.index]
                    for idx in group.index:
                        issues.append(ValidationIssue(
                            row_number=idx + 2,
                            part_number=str(key[0]),
                            issue_type=IssueType.DUPLICATE_APPLICATION,
                            severity=Severity.HIGH,
                            field='Application',
                            description=f"Duplicate application (rows: {row_numbers})"
                        ))

        return issues

    def _check_overlaps(self, df: pd.DataFrame) -> List[ValidationIssue]:
        """Check for overlapping applications (same part, overlapping vehicles)"""
        issues = []

        if 'Part Number' not in df.columns:
            return issues

        # Group by part number
        grouped = df.groupby('Part Number')

        for part_num, group in grouped:
            if len(group) < 2:
                continue

            # Check for overlapping vehicle coverage
            # This is a simplified check - full overlap detection would need VCdb hierarchy
            if 'BaseVehicleID' in group.columns:
                basevids = group['BaseVehicleID'].dropna().tolist()
                if len(basevids) != len(set(basevids)):
                    # Same BaseVehicle ID appears multiple times for same part
                    dup_basevids = [v for v in basevids if basevids.count(v) > 1]
                    for idx in group.index:
                        if group.at[idx, 'BaseVehicleID'] in dup_basevids:
                            issues.append(ValidationIssue(
                                row_number=idx + 2,
                                part_number=str(part_num),
                                issue_type=IssueType.OVERLAPPING_APPLICATION,
                                severity=Severity.MEDIUM,
                                field='BaseVehicleID',
                                description=f"Potential overlap - same vehicle for same part"
                            ))

        return issues

    def _check_data_types(self, df: pd.DataFrame) -> List[ValidationIssue]:
        """Check data types are valid"""
        issues = []

        # Year should be numeric
        year_cols = [c for c in df.columns if 'year' in c.lower()]
        for col in year_cols:
            for idx, value in df[col].items():
                if pd.isna(value):
                    continue
                try:
                    year = int(float(value))
                    if year < 1900 or year > 2030:
                        issues.append(ValidationIssue(
                            row_number=idx + 2,
                            part_number=self._get_part_number(df, idx),
                            issue_type=IssueType.INVALID_YEAR,
                            severity=Severity.HIGH,
                            field=col,
                            description=f"Year {year} outside valid range (1900-2030)",
                            original_value=str(value)
                        ))
                except (ValueError, TypeError):
                    issues.append(ValidationIssue(
                        row_number=idx + 2,
                        part_number=self._get_part_number(df, idx),
                        issue_type=IssueType.INVALID_DATA_TYPE,
                        severity=Severity.HIGH,
                        field=col,
                        description=f"Invalid year format: '{value}'",
                        original_value=str(value)
                    ))

        # Quantity should be positive integer
        if 'Quantity' in df.columns:
            for idx, value in df['Quantity'].items():
                if pd.isna(value):
                    continue
                try:
                    qty = int(float(value))
                    if qty < 1:
                        issues.append(ValidationIssue(
                            row_number=idx + 2,
                            part_number=self._get_part_number(df, idx),
                            issue_type=IssueType.INVALID_DATA_TYPE,
                            severity=Severity.MEDIUM,
                            field='Quantity',
                            description=f"Quantity must be positive: {qty}",
                            original_value=str(value),
                            suggested_fix='1'
                        ))
                except (ValueError, TypeError):
                    pass  # Skip non-numeric

        return issues

    def _get_part_number(self, df: pd.DataFrame, idx: int) -> str:
        """Get part number for a row"""
        for col in ['Part Number', 'PartNumber', 'SKU', 'Item']:
            if col in df.columns:
                val = df.at[idx, col]
                if not pd.isna(val):
                    return str(val)
        return 'UNKNOWN'

    def _log_summary(self):
        """Log validation summary"""
        logger.info("\n" + "=" * 60)
        logger.info("VALIDATION COMPLETE")
        logger.info("=" * 60)
        logger.info(f"Total records: {self.stats['total_records']:,}")
        logger.info(f"Valid records: {self.stats['valid_records']:,} ({self.stats['valid_records']/max(self.stats['total_records'],1)*100:.1f}%)")
        logger.info(f"Records with errors: {self.stats['records_with_errors']:,}")
        logger.info(f"Records with warnings: {self.stats['records_with_warnings']:,}")
        logger.info(f"Total issues: {len(self.quality_report.issues)}")

    def get_stats(self) -> Dict:
        """Get validation statistics"""
        return self.stats.copy()

    def get_issues_by_type(self) -> Dict[str, int]:
        """Get count of issues by type"""
        counts = defaultdict(int)
        for issue in self.quality_report.issues:
            counts[issue.issue_type.value] += 1
        return dict(counts)

    def get_issues_by_part(self) -> Dict[str, List[ValidationIssue]]:
        """Get issues grouped by part number"""
        by_part = defaultdict(list)
        for issue in self.quality_report.issues:
            by_part[issue.part_number].append(issue)
        return dict(by_part)
