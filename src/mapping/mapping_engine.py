"""
Mapping Engine
==============

Orchestrate VCdb, PCdb, and Qdb mapping operations.
"""

import pandas as pd
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Any
from datetime import datetime
import json

from .vcdb_mapper import VCdbMapper
from .pcdb_mapper import PCdbMapper
from ..utils.logging_config import get_logger
from ..utils.models import (
    DataQualityReport, ValidationIssue, ProcessingStats,
    Severity, IssueType
)

logger = get_logger(__name__)


class MappingEngine:
    """
    Main mapping engine that orchestrates all reference data mapping

    Handles:
    - VCdb vehicle mapping
    - PCdb part type mapping
    - Qdb qualifier mapping (future)
    - Audit trail and decision logging
    """

    def __init__(
        self,
        vcdb_data: Optional[Dict] = None,
        pcdb_data: Optional[Dict] = None,
        config: Optional[Dict] = None
    ):
        """
        Initialize the mapping engine

        Args:
            vcdb_data: VCdb reference data
            pcdb_data: PCdb reference data
            config: Configuration options
        """
        self.config = config or {}

        # Initialize mappers
        self.vcdb_mapper = VCdbMapper(vcdb_data=vcdb_data)
        self.pcdb_mapper = PCdbMapper()

        # Tracking
        self.stats = ProcessingStats()
        self.quality_report = DataQualityReport()
        self.mapping_decisions: List[Dict] = []

    def map_data(
        self,
        df: pd.DataFrame,
        column_mapping: Optional[Dict[str, str]] = None,
        map_vehicles: bool = True,
        map_part_types: bool = True
    ) -> Tuple[pd.DataFrame, DataQualityReport]:
        """
        Run the full mapping pipeline

        Args:
            df: DataFrame to map
            column_mapping: Column name mappings
            map_vehicles: Whether to map to VCdb
            map_part_types: Whether to map to PCdb

        Returns:
            Tuple of (mapped DataFrame, quality report)
        """
        logger.info("=" * 60)
        logger.info("Starting reference data mapping")
        logger.info("=" * 60)

        self.stats = ProcessingStats(input_records=len(df))
        self.quality_report = DataQualityReport(total_records=len(df))

        # Auto-detect columns if needed
        if column_mapping is None:
            column_mapping = self._auto_detect_columns(df)
            logger.info(f"Auto-detected columns: {column_mapping}")

        # Create working copy
        mapped_df = df.copy()

        # VCdb mapping
        if map_vehicles and all(k in column_mapping for k in ['year', 'make', 'model']):
            logger.info("\n--- Mapping to VCdb ---")

            mapped_df, issues = self.vcdb_mapper.map_dataframe(
                mapped_df,
                year_col=column_mapping['year'],
                make_col=column_mapping['make'],
                model_col=column_mapping['model'],
                submodel_col=column_mapping.get('submodel')
            )

            for issue in issues:
                self.quality_report.add_issue(issue)

            # Log mapping summary
            vcdb_stats = self.vcdb_mapper.get_stats()
            auto_mapped = vcdb_stats['exact_matches'] + vcdb_stats['fuzzy_matches']
            needs_review = vcdb_stats['multiple_matches'] + vcdb_stats['no_matches']

            logger.info(f"  Auto-mapped: {auto_mapped} ({auto_mapped/len(df)*100:.1f}%)")
            logger.info(f"  Needs review: {needs_review} ({needs_review/len(df)*100:.1f}%)")

        # PCdb mapping
        if map_part_types and 'description' in column_mapping:
            logger.info("\n--- Mapping to PCdb ---")

            mapped_df, issues = self.pcdb_mapper.map_dataframe(
                mapped_df,
                description_col=column_mapping['description']
            )

            for issue in issues:
                self.quality_report.add_issue(issue)

        # Finalize
        self.stats.output_records = len(mapped_df)
        self.stats.finish()
        self._calculate_quality_metrics(mapped_df)

        self._log_summary()

        return mapped_df, self.quality_report

    def _auto_detect_columns(self, df: pd.DataFrame) -> Dict[str, str]:
        """Auto-detect column mapping"""
        mapping = {}
        cols_lower = {str(c).lower(): c for c in df.columns}

        patterns = {
            'part_number': ['part number', 'part no', 'part#', 'partnumber', 'sku'],
            'year': ['year', 'model year', 'yr'],
            'make': ['make', 'vehicle make'],
            'model': ['model', 'vehicle model'],
            'submodel': ['submodel', 'sub model', 'sub-model', 'trim'],
            'description': ['description', 'desc', 'part description', 'title', 'product name'],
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
        """Calculate quality metrics"""
        # Count records with successful VCdb mapping
        if 'BaseVehicleID' in df.columns:
            mapped_count = df['BaseVehicleID'].notna().sum()
        else:
            mapped_count = len(df)

        self.quality_report.clean_records = mapped_count
        self.quality_report.records_with_issues = len(df) - mapped_count

    def _log_summary(self):
        """Log mapping summary"""
        logger.info("\n" + "=" * 60)
        logger.info("MAPPING COMPLETE")
        logger.info("=" * 60)
        logger.info(f"Duration: {self.stats.duration_seconds:.1f} seconds")
        logger.info(f"Records processed: {self.stats.input_records:,}")
        logger.info(f"Quality score: {self.quality_report.quality_score:.1f}%")

    def get_manual_review_items(self) -> Dict[str, Any]:
        """Get items needing manual review"""
        return {
            'unmatched_vehicles': self.vcdb_mapper.get_unmatched(),
            'unmatched_parts': self.pcdb_mapper.get_unmatched(),
            'vcdb_stats': self.vcdb_mapper.get_stats(),
            'pcdb_stats': self.pcdb_mapper.get_stats()
        }

    def save_mapping_decisions(self, output_path: str):
        """Save mapping decisions for audit"""
        decisions = {
            'timestamp': datetime.now().isoformat(),
            'vcdb_stats': self.vcdb_mapper.get_stats(),
            'pcdb_stats': self.pcdb_mapper.get_stats(),
            'unmatched_vehicles': self.vcdb_mapper.get_unmatched()[:100],  # First 100
            'unmatched_parts': self.pcdb_mapper.get_unmatched()[:100],
        }

        with open(output_path, 'w') as f:
            json.dump(decisions, f, indent=2)

        logger.info(f"Mapping decisions saved to: {output_path}")

    def generate_mapping_report(self, output_path: str):
        """Generate a mapping report"""
        vcdb_stats = self.vcdb_mapper.get_stats()
        pcdb_stats = self.pcdb_mapper.get_stats()

        report = f"""# Reference Data Mapping Report

Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}

---

## VCdb Vehicle Mapping

| Metric | Count | Percentage |
|--------|-------|------------|
| Total Lookups | {vcdb_stats['total_lookups']} | 100% |
| Exact Matches | {vcdb_stats['exact_matches']} | {vcdb_stats['exact_matches']/max(vcdb_stats['total_lookups'],1)*100:.1f}% |
| Fuzzy Matches | {vcdb_stats['fuzzy_matches']} | {vcdb_stats['fuzzy_matches']/max(vcdb_stats['total_lookups'],1)*100:.1f}% |
| Multiple Options | {vcdb_stats['multiple_matches']} | {vcdb_stats['multiple_matches']/max(vcdb_stats['total_lookups'],1)*100:.1f}% |
| No Match | {vcdb_stats['no_matches']} | {vcdb_stats['no_matches']/max(vcdb_stats['total_lookups'],1)*100:.1f}% |

### Unmatched Vehicles (Top 20)

"""
        for vehicle in self.vcdb_mapper.get_unmatched()[:20]:
            report += f"- {vehicle['year']} {vehicle['make']} {vehicle['model']}\n"

        report += f"""
---

## PCdb Part Type Mapping

| Metric | Count | Percentage |
|--------|-------|------------|
| Total Lookups | {pcdb_stats['total_lookups']} | 100% |
| Exact Matches | {pcdb_stats['exact_matches']} | {pcdb_stats['exact_matches']/max(pcdb_stats['total_lookups'],1)*100:.1f}% |
| Keyword Matches | {pcdb_stats['keyword_matches']} | {pcdb_stats['keyword_matches']/max(pcdb_stats['total_lookups'],1)*100:.1f}% |
| No Match | {pcdb_stats['no_matches']} | {pcdb_stats['no_matches']/max(pcdb_stats['total_lookups'],1)*100:.1f}% |

### Unmatched Part Descriptions (Top 20)

"""
        for desc in self.pcdb_mapper.get_unmatched()[:20]:
            report += f"- {desc[:60]}{'...' if len(desc) > 60 else ''}\n"

        report += """
---

## Next Steps

1. Review unmatched vehicles - may need VCdb updates or manual mapping
2. Review unmatched part types - may need PCdb category selection
3. Review multiple-match vehicles - select correct BaseVehicle ID
4. Re-run mapping after manual corrections
"""

        with open(output_path, 'w') as f:
            f.write(report)

        logger.info(f"Mapping report saved to: {output_path}")
