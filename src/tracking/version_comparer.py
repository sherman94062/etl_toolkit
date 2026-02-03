"""
Version Comparer
================

Compare different versions of data files to track changes and verify fixes.
"""

import pandas as pd
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Set
from dataclasses import dataclass
from datetime import datetime

from ..utils.logging_config import get_logger

logger = get_logger(__name__)


@dataclass
class DataDifference:
    """Represents a difference between two data versions"""
    diff_type: str  # 'added', 'removed', 'modified'
    row_key: str  # Part number or identifier
    field: Optional[str] = None
    old_value: Optional[str] = None
    new_value: Optional[str] = None
    row_number_old: Optional[int] = None
    row_number_new: Optional[int] = None


class VersionComparer:
    """
    Compare different versions of data files

    Features:
    - Detect added/removed/modified rows
    - Track field-level changes
    - Generate diff reports
    - Verify expected fixes were made
    """

    def __init__(self, key_column: str = 'Part Number'):
        """
        Initialize the comparer

        Args:
            key_column: Column to use as unique identifier for rows
        """
        self.key_column = key_column
        self.differences: List[DataDifference] = []

    def compare(
        self,
        old_df: pd.DataFrame,
        new_df: pd.DataFrame,
        compare_columns: Optional[List[str]] = None
    ) -> List[DataDifference]:
        """
        Compare two DataFrames and find differences

        Args:
            old_df: Previous version of data
            new_df: New version of data
            compare_columns: Specific columns to compare (None = all common columns)

        Returns:
            List of DataDifference objects
        """
        logger.info(f"Comparing data versions ({len(old_df)} vs {len(new_df)} rows)")

        self.differences = []

        # Validate key column exists
        if self.key_column not in old_df.columns or self.key_column not in new_df.columns:
            logger.error(f"Key column '{self.key_column}' not found in both DataFrames")
            return []

        # Determine columns to compare
        if compare_columns is None:
            compare_columns = list(set(old_df.columns) & set(new_df.columns))
            compare_columns = [c for c in compare_columns if c != self.key_column]

        # Create key-indexed versions
        old_indexed = old_df.set_index(self.key_column)
        new_indexed = new_df.set_index(self.key_column)

        old_keys = set(old_indexed.index)
        new_keys = set(new_indexed.index)

        # Find added rows
        added_keys = new_keys - old_keys
        for key in added_keys:
            row_num = new_df[new_df[self.key_column] == key].index[0] + 2
            self.differences.append(DataDifference(
                diff_type='added',
                row_key=str(key),
                row_number_new=row_num
            ))

        # Find removed rows
        removed_keys = old_keys - new_keys
        for key in removed_keys:
            row_num = old_df[old_df[self.key_column] == key].index[0] + 2
            self.differences.append(DataDifference(
                diff_type='removed',
                row_key=str(key),
                row_number_old=row_num
            ))

        # Find modified rows
        common_keys = old_keys & new_keys
        for key in common_keys:
            old_row = old_indexed.loc[key]
            new_row = new_indexed.loc[key]

            for col in compare_columns:
                if col not in old_row.index or col not in new_row.index:
                    continue

                old_val = old_row[col] if not isinstance(old_row, pd.DataFrame) else old_row[col].iloc[0]
                new_val = new_row[col] if not isinstance(new_row, pd.DataFrame) else new_row[col].iloc[0]

                # Handle NaN comparisons
                if pd.isna(old_val) and pd.isna(new_val):
                    continue

                if pd.isna(old_val) or pd.isna(new_val) or str(old_val) != str(new_val):
                    old_row_num = old_df[old_df[self.key_column] == key].index[0] + 2
                    new_row_num = new_df[new_df[self.key_column] == key].index[0] + 2

                    self.differences.append(DataDifference(
                        diff_type='modified',
                        row_key=str(key),
                        field=col,
                        old_value=str(old_val) if not pd.isna(old_val) else None,
                        new_value=str(new_val) if not pd.isna(new_val) else None,
                        row_number_old=old_row_num,
                        row_number_new=new_row_num
                    ))

        logger.info(f"Found {len(self.differences)} differences")
        logger.info(f"  Added: {len([d for d in self.differences if d.diff_type == 'added'])}")
        logger.info(f"  Removed: {len([d for d in self.differences if d.diff_type == 'removed'])}")
        logger.info(f"  Modified: {len([d for d in self.differences if d.diff_type == 'modified'])}")

        return self.differences

    def get_summary(self) -> Dict:
        """Get summary of differences"""
        return {
            'total_differences': len(self.differences),
            'rows_added': len([d for d in self.differences if d.diff_type == 'added']),
            'rows_removed': len([d for d in self.differences if d.diff_type == 'removed']),
            'fields_modified': len([d for d in self.differences if d.diff_type == 'modified']),
            'unique_rows_modified': len(set(
                d.row_key for d in self.differences if d.diff_type == 'modified'
            ))
        }

    def get_modified_fields(self) -> Dict[str, int]:
        """Get count of modifications by field"""
        field_counts = {}
        for diff in self.differences:
            if diff.diff_type == 'modified' and diff.field:
                field_counts[diff.field] = field_counts.get(diff.field, 0) + 1
        return field_counts

    def verify_fixes(
        self,
        expected_fixes: List[Dict]
    ) -> Tuple[List[Dict], List[Dict]]:
        """
        Verify that expected fixes were made

        Args:
            expected_fixes: List of expected changes
                [{'part_number': 'X', 'field': 'Y', 'expected_value': 'Z'}, ...]

        Returns:
            Tuple of (verified_fixes, missing_fixes)
        """
        verified = []
        missing = []

        for expected in expected_fixes:
            part_num = expected.get('part_number')
            field = expected.get('field')
            expected_value = expected.get('expected_value')

            # Find matching difference
            found = False
            for diff in self.differences:
                if (diff.row_key == part_num and
                    diff.field == field and
                    diff.diff_type == 'modified'):
                    if expected_value is None or str(diff.new_value) == str(expected_value):
                        verified.append({
                            **expected,
                            'actual_value': diff.new_value,
                            'old_value': diff.old_value
                        })
                        found = True
                        break

            if not found:
                missing.append(expected)

        logger.info(f"Fix verification: {len(verified)} verified, {len(missing)} missing")
        return verified, missing

    def generate_diff_report(self, output_path: str) -> str:
        """Generate a diff report"""
        summary = self.get_summary()

        report = f"""# Data Version Comparison Report

**Generated:** {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}

---

## Summary

| Change Type | Count |
|-------------|-------|
| Rows Added | {summary['rows_added']} |
| Rows Removed | {summary['rows_removed']} |
| Fields Modified | {summary['fields_modified']} |
| Unique Rows Modified | {summary['unique_rows_modified']} |

---

## Modifications by Field

| Field | Changes |
|-------|---------|
"""
        for field, count in sorted(self.get_modified_fields().items(), key=lambda x: -x[1]):
            report += f"| {field} | {count} |\n"

        # Added rows
        added = [d for d in self.differences if d.diff_type == 'added']
        if added:
            report += f"""
---

## Added Rows ({len(added)})

| Part Number | Row |
|-------------|-----|
"""
            for diff in added[:50]:
                report += f"| {diff.row_key} | {diff.row_number_new} |\n"
            if len(added) > 50:
                report += f"\n*...and {len(added) - 50} more*\n"

        # Removed rows
        removed = [d for d in self.differences if d.diff_type == 'removed']
        if removed:
            report += f"""
---

## Removed Rows ({len(removed)})

| Part Number | Original Row |
|-------------|--------------|
"""
            for diff in removed[:50]:
                report += f"| {diff.row_key} | {diff.row_number_old} |\n"
            if len(removed) > 50:
                report += f"\n*...and {len(removed) - 50} more*\n"

        # Modified fields (sample)
        modified = [d for d in self.differences if d.diff_type == 'modified']
        if modified:
            report += f"""
---

## Modified Fields (Sample - First 100)

| Part Number | Field | Old Value | New Value |
|-------------|-------|-----------|-----------|
"""
            for diff in modified[:100]:
                old = (diff.old_value or '')[:30]
                new = (diff.new_value or '')[:30]
                report += f"| {diff.row_key} | {diff.field} | {old} | {new} |\n"
            if len(modified) > 100:
                report += f"\n*...and {len(modified) - 100} more modifications*\n"

        with open(output_path, 'w') as f:
            f.write(report)

        logger.info(f"Diff report saved to: {output_path}")
        return output_path

    def generate_excel_diff(self, output_path: str) -> str:
        """Generate Excel diff report"""
        with pd.ExcelWriter(output_path, engine='openpyxl') as writer:
            # Summary
            summary = self.get_summary()
            pd.DataFrame([summary]).to_excel(writer, sheet_name='Summary', index=False)

            # All differences
            diff_data = []
            for diff in self.differences:
                diff_data.append({
                    'Type': diff.diff_type,
                    'Part Number': diff.row_key,
                    'Field': diff.field,
                    'Old Value': diff.old_value,
                    'New Value': diff.new_value,
                    'Old Row': diff.row_number_old,
                    'New Row': diff.row_number_new
                })

            if diff_data:
                pd.DataFrame(diff_data).to_excel(writer, sheet_name='All Changes', index=False)

            # Added rows
            added = [d for d in self.differences if d.diff_type == 'added']
            if added:
                added_df = pd.DataFrame([{'Part Number': d.row_key, 'Row': d.row_number_new} for d in added])
                added_df.to_excel(writer, sheet_name='Added Rows', index=False)

            # Removed rows
            removed = [d for d in self.differences if d.diff_type == 'removed']
            if removed:
                removed_df = pd.DataFrame([{'Part Number': d.row_key, 'Row': d.row_number_old} for d in removed])
                removed_df.to_excel(writer, sheet_name='Removed Rows', index=False)

            # Modified fields
            modified = [d for d in self.differences if d.diff_type == 'modified']
            if modified:
                mod_df = pd.DataFrame([{
                    'Part Number': d.row_key,
                    'Field': d.field,
                    'Old Value': d.old_value,
                    'New Value': d.new_value
                } for d in modified])
                mod_df.to_excel(writer, sheet_name='Modified Fields', index=False)

        logger.info(f"Excel diff saved to: {output_path}")
        return output_path
