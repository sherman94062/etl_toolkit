"""
Main Data Cleaner Pipeline
==========================

Orchestrates all cleansing operations into a single pipeline.
"""

import pandas as pd
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Any
from datetime import datetime

from .standardizers import MakeStandardizer, ModelStandardizer
from .year_expander import YearRangeExpander, detect_year_ranges
from .engine_parser import EngineParser
from .qualifier_extractor import QualifierExtractor
from ..utils.logging_config import get_logger
from ..utils.models import (
    DataQualityReport, ValidationIssue, ProcessingStats,
    Severity, IssueType
)

logger = get_logger(__name__)


class DataCleaner:
    """
    Main data cleaning pipeline

    Orchestrates:
    1. Make name standardization
    2. Model name standardization
    3. Year range expansion
    4. Engine description parsing
    5. Qualifier extraction

    Produces clean, ACES-ready data with full audit trail.
    """

    def __init__(self, config: Optional[Dict] = None):
        """
        Initialize the data cleaner

        Args:
            config: Optional configuration dict with keys:
                - expand_years: bool (default True)
                - parse_engines: bool (default True)
                - extract_qualifiers: bool (default True)
                - custom_make_mappings: dict
        """
        self.config = config or {}

        # Initialize components
        self.make_standardizer = MakeStandardizer(
            custom_mappings=self.config.get('custom_make_mappings')
        )
        self.model_standardizer = ModelStandardizer()
        self.year_expander = YearRangeExpander()
        self.engine_parser = EngineParser()
        self.qualifier_extractor = QualifierExtractor()

        # Track processing
        self.stats = ProcessingStats()
        self.quality_report = DataQualityReport()

    def clean(
        self,
        df: pd.DataFrame,
        column_mapping: Optional[Dict[str, str]] = None,
        output_path: Optional[str] = None
    ) -> Tuple[pd.DataFrame, DataQualityReport]:
        """
        Run the full cleaning pipeline

        Args:
            df: DataFrame to clean
            column_mapping: Optional mapping of standard names to actual column names
                e.g., {'make': 'Vehicle Make', 'year': 'Model Year'}
            output_path: Optional path to save cleaned data

        Returns:
            Tuple of (cleaned DataFrame, quality report)
        """
        logger.info("=" * 60)
        logger.info("Starting data cleaning pipeline")
        logger.info("=" * 60)

        self.stats = ProcessingStats(input_records=len(df))
        self.quality_report = DataQualityReport(total_records=len(df))

        # Auto-detect columns if not provided
        if column_mapping is None:
            column_mapping = self._auto_detect_columns(df)
            logger.info(f"Auto-detected columns: {column_mapping}")

        # Create a copy to avoid modifying original
        cleaned_df = df.copy()

        # Step 1: Standardize Make names
        if 'make' in column_mapping:
            logger.info("\n--- Step 1: Standardizing Make names ---")
            cleaned_df, issues = self.make_standardizer.standardize_column(
                cleaned_df, column_mapping['make']
            )
            for issue in issues:
                self.quality_report.add_issue(issue)
            logger.info(f"  Stats: {self.make_standardizer.get_stats()}")

        # Step 2: Standardize Model names
        if 'model' in column_mapping:
            logger.info("\n--- Step 2: Standardizing Model names ---")
            cleaned_df = self.model_standardizer.standardize_column(
                cleaned_df, column_mapping['model']
            )

        # Step 3: Expand year ranges
        if 'year' in column_mapping and self.config.get('expand_years', True):
            logger.info("\n--- Step 3: Expanding year ranges ---")

            # First detect what we're dealing with
            year_stats = detect_year_ranges(cleaned_df, column_mapping['year'])
            logger.info(f"  Year analysis: {year_stats['rows_with_ranges']} rows with ranges")

            if year_stats['rows_with_ranges'] > 0:
                cleaned_df, issues = self.year_expander.expand_dataframe(
                    cleaned_df, column_mapping['year']
                )
                for issue in issues:
                    self.quality_report.add_issue(issue)

                self.stats.records_expanded = self.year_expander.stats['rows_expanded']
                logger.info(f"  Expanded {len(df)} rows to {len(cleaned_df)} rows")

        # Step 4: Parse engine descriptions
        if 'engine' in column_mapping and self.config.get('parse_engines', True):
            logger.info("\n--- Step 4: Parsing engine descriptions ---")
            cleaned_df, issues = self.engine_parser.parse_column(
                cleaned_df, column_mapping['engine']
            )
            for issue in issues:
                self.quality_report.add_issue(issue)
            logger.info(f"  Stats: {self.engine_parser.get_stats()}")

        # Step 5: Extract qualifiers from notes
        if 'notes' in column_mapping and self.config.get('extract_qualifiers', True):
            logger.info("\n--- Step 5: Extracting qualifiers ---")
            cleaned_df, issues = self.qualifier_extractor.extract_column(
                cleaned_df, column_mapping['notes']
            )
            for issue in issues:
                self.quality_report.add_issue(issue)
            logger.info(f"  Stats: {self.qualifier_extractor.get_stats()}")

        # Calculate final quality metrics
        self.stats.output_records = len(cleaned_df)
        self.stats.finish()
        self._calculate_quality_metrics(cleaned_df)

        # Save if output path provided
        if output_path:
            self._save_output(cleaned_df, output_path)

        # Log summary
        self._log_summary()

        return cleaned_df, self.quality_report

    def _auto_detect_columns(self, df: pd.DataFrame) -> Dict[str, str]:
        """Auto-detect column mapping based on column names"""
        mapping = {}
        cols_lower = {str(c).lower(): c for c in df.columns}

        patterns = {
            'part_number': ['part number', 'part no', 'part#', 'partnumber', 'sku', 'item'],
            'make': ['make', 'vehicle make', 'manufacturer'],
            'model': ['model', 'vehicle model'],
            'year': ['year', 'model year', 'yr'],
            'engine': ['engine', 'motor', 'displacement'],
            'notes': ['notes', 'note', 'comments', 'comment', 'qualifier', 'qualifiers'],
        }

        for field, keywords in patterns.items():
            for keyword in keywords:
                for col_lower, col_original in cols_lower.items():
                    if keyword in col_lower:
                        mapping[field] = col_original
                        break
                if field in mapping:
                    break

        return mapping

    def _calculate_quality_metrics(self, df: pd.DataFrame):
        """Calculate final quality metrics"""
        # Count rows without critical issues
        critical_rows = set()
        for issue in self.quality_report.issues:
            if issue.severity == Severity.CRITICAL:
                critical_rows.add(issue.row_number)

        self.quality_report.records_with_issues = len(critical_rows)
        self.quality_report.clean_records = len(df) - len(critical_rows)
        self.quality_report.total_records = len(df)

    def _save_output(self, df: pd.DataFrame, output_path: str):
        """Save cleaned data to file"""
        path = Path(output_path)
        suffix = path.suffix.lower()

        if suffix == '.xlsx':
            df.to_excel(output_path, index=False)
        elif suffix == '.csv':
            df.to_csv(output_path, index=False)
        else:
            df.to_excel(output_path + '.xlsx', index=False)

        logger.info(f"Cleaned data saved to: {output_path}")

    def _log_summary(self):
        """Log processing summary"""
        logger.info("\n" + "=" * 60)
        logger.info("CLEANING PIPELINE COMPLETE")
        logger.info("=" * 60)
        logger.info(f"Duration: {self.stats.duration_seconds:.1f} seconds")
        logger.info(f"Input records: {self.stats.input_records:,}")
        logger.info(f"Output records: {self.stats.output_records:,}")
        logger.info(f"Quality score: {self.quality_report.quality_score:.1f}%")
        logger.info(f"Total issues: {len(self.quality_report.issues)}")

        # Summarize by severity
        summary = self.quality_report.summary()
        if 'issue_counts' in summary:
            for severity, count in summary['issue_counts'].items():
                logger.info(f"  {severity}: {count}")

        # Report unknown values for manual review
        unknown_makes = self.make_standardizer.get_unknown_makes()
        if unknown_makes:
            logger.info(f"\nUnknown makes needing mapping ({len(unknown_makes)}):")
            for make in unknown_makes[:10]:
                logger.info(f"  - {make}")
            if len(unknown_makes) > 10:
                logger.info(f"  ... and {len(unknown_makes) - 10} more")

        unparseable_engines = self.engine_parser.get_unparseable()
        if unparseable_engines:
            logger.info(f"\nUnparseable engines ({len(unparseable_engines)}):")
            for engine in unparseable_engines[:10]:
                logger.info(f"  - {engine}")

    def get_manual_review_items(self) -> Dict[str, List]:
        """Get all items needing manual review"""
        return {
            'unknown_makes': self.make_standardizer.get_unknown_makes(),
            'unparseable_engines': self.engine_parser.get_unparseable(),
            'unknown_qualifiers': self.qualifier_extractor.get_unknown_qualifiers(),
            'critical_issues': [
                i.to_dict() for i in self.quality_report.issues
                if i.severity == Severity.CRITICAL
            ]
        }

    def save_review_report(self, output_path: str):
        """Save manual review items to a report file"""
        review_items = self.get_manual_review_items()

        report = f"""# Manual Review Required

Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}

## Summary

| Category | Count |
|----------|-------|
| Unknown Makes | {len(review_items['unknown_makes'])} |
| Unparseable Engines | {len(review_items['unparseable_engines'])} |
| Unknown Qualifiers | {len(review_items['unknown_qualifiers'])} |
| Critical Issues | {len(review_items['critical_issues'])} |

---

## Unknown Makes

These make names could not be automatically standardized:

"""
        for make in review_items['unknown_makes']:
            report += f"- `{make}`\n"

        report += """
---

## Unparseable Engines

These engine descriptions could not be fully parsed:

"""
        for engine in review_items['unparseable_engines']:
            report += f"- `{engine}`\n"

        report += """
---

## Unknown Qualifiers

These qualifier phrases need Qdb mapping:

"""
        for qual in review_items['unknown_qualifiers']:
            report += f"- `{qual}`\n"

        report += """
---

## Critical Issues

These issues must be fixed before import:

| Row | Part Number | Issue | Description |
|-----|-------------|-------|-------------|
"""
        for issue in review_items['critical_issues']:
            report += f"| {issue['row_number']} | {issue['part_number']} | {issue['issue_type']} | {issue['description']} |\n"

        with open(output_path, 'w') as f:
            f.write(report)

        logger.info(f"Review report saved to: {output_path}")


def quick_clean(
    file_path: str,
    output_path: Optional[str] = None,
    **config
) -> Tuple[pd.DataFrame, DataQualityReport]:
    """
    Convenience function for quick cleaning

    Args:
        file_path: Path to input file
        output_path: Path for output (default: input_CLEANED.xlsx)
        **config: Additional configuration options

    Returns:
        Tuple of (cleaned DataFrame, quality report)
    """
    # Load file
    suffix = Path(file_path).suffix.lower()
    if suffix in ['.xlsx', '.xls']:
        df = pd.read_excel(file_path)
    else:
        df = pd.read_csv(file_path)

    # Generate output path if not provided
    if output_path is None:
        input_path = Path(file_path)
        output_path = str(input_path.parent / f"{input_path.stem}_CLEANED{input_path.suffix}")

    # Clean
    cleaner = DataCleaner(config)
    cleaned_df, quality_report = cleaner.clean(df, output_path=output_path)

    # Save review report
    review_path = str(Path(output_path).parent / f"{Path(output_path).stem}_REVIEW.md")
    cleaner.save_review_report(review_path)

    return cleaned_df, quality_report
