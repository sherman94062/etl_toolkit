"""
Year Range Expander
===================

Expand year ranges (e.g., "2015-2020") into individual rows
with proper handling of edge cases and century boundaries.
"""

import pandas as pd
from typing import List, Dict, Optional, Tuple, Any
import re

from ..utils.logging_config import get_logger
from ..utils.models import ValidationIssue, Severity, IssueType

logger = get_logger(__name__)


class YearRangeExpander:
    """
    Expand year ranges into individual year rows

    Handles:
    - Full year ranges: "2015-2020"
    - Abbreviated ranges: "15-20"
    - Single years: "2015"
    - Comma-separated: "2015, 2017, 2019"
    - Mixed formats: "2015-17, 2019"
    - Century boundaries: "1998-2002"
    """

    # Current year for validation
    CURRENT_YEAR = 2024
    MIN_VALID_YEAR = 1900
    MAX_VALID_YEAR = 2030  # Allow some future years

    def __init__(self):
        self.stats = {
            'total_processed': 0,
            'rows_expanded': 0,
            'years_generated': 0,
            'invalid_years': 0
        }
        self.issues: List[ValidationIssue] = []

    def parse_year_string(self, year_str: str) -> List[int]:
        """
        Parse a year string into a list of individual years

        Args:
            year_str: Year string to parse

        Returns:
            List of individual years

        Examples:
            "2015-2020" -> [2015, 2016, 2017, 2018, 2019, 2020]
            "15-20" -> [2015, 2016, 2017, 2018, 2019, 2020]
            "2015, 2017, 2019" -> [2015, 2017, 2019]
            "2015-17, 2019" -> [2015, 2016, 2017, 2019]
            "1998-02" -> [1998, 1999, 2000, 2001, 2002]
        """
        if pd.isna(year_str):
            return []

        year_str = str(year_str).strip()
        all_years = []

        # Split by comma first for comma-separated values
        parts = [p.strip() for p in year_str.split(',')]

        for part in parts:
            if not part:
                continue

            # Check for range (dash)
            if '-' in part:
                years = self._parse_range(part)
                all_years.extend(years)
            else:
                # Single year
                year = self._parse_single_year(part)
                if year:
                    all_years.append(year)

        # Remove duplicates and sort
        return sorted(list(set(all_years)))

    def _parse_range(self, range_str: str) -> List[int]:
        """Parse a year range string"""
        match = re.match(r'^(\d{2,4})\s*-\s*(\d{2,4})$', range_str.strip())
        if not match:
            logger.warning(f"Could not parse year range: '{range_str}'")
            return []

        start_str, end_str = match.groups()
        start = int(start_str)
        end = int(end_str)

        # Handle 2-digit years
        if start < 100:
            start = self._expand_two_digit_year(start, reference_year=None)
        if end < 100:
            # For end year, use start year as reference for century
            end = self._expand_two_digit_year(end, reference_year=start)

        # Handle century boundary crossing (e.g., 1998-02)
        if end < start and end < 100:
            # Already handled above, but check again
            end = self._expand_two_digit_year(int(end_str), reference_year=start)

        # Validate range
        if end < start:
            logger.warning(f"Invalid year range (end < start): {start}-{end}")
            return []

        if end - start > 50:
            logger.warning(f"Suspicious year range (>50 years): {start}-{end}")
            self.stats['invalid_years'] += 1
            return []

        return list(range(start, end + 1))

    def _parse_single_year(self, year_str: str) -> Optional[int]:
        """Parse a single year string"""
        try:
            # Remove any non-numeric characters
            cleaned = re.sub(r'[^\d]', '', year_str.strip())
            if not cleaned:
                return None

            year = int(cleaned)

            # Handle 2-digit years
            if year < 100:
                year = self._expand_two_digit_year(year)

            # Validate
            if not self._is_valid_year(year):
                logger.warning(f"Invalid year: {year}")
                self.stats['invalid_years'] += 1
                return None

            return year

        except ValueError:
            logger.warning(f"Could not parse year: '{year_str}'")
            return None

    def _expand_two_digit_year(self, year: int, reference_year: Optional[int] = None) -> int:
        """
        Expand a 2-digit year to 4 digits

        Logic:
        - If reference year provided, assume same century unless crossing boundary
        - If no reference, use sliding window (50 years back, 10 years forward)
        """
        if year >= 100:
            return year

        if reference_year:
            # Use reference year's century
            century = (reference_year // 100) * 100

            # Check for century crossing
            # If end year is less than start year's last 2 digits, it's next century
            ref_two_digit = reference_year % 100
            if year < ref_two_digit - 50:  # Significant gap, likely next century
                century += 100

            return century + year

        else:
            # Default sliding window based on current year
            current_two_digit = self.CURRENT_YEAR % 100

            if year <= current_two_digit + 10:  # Within 10 years of current
                return 2000 + year
            else:
                return 1900 + year

    def _is_valid_year(self, year: int) -> bool:
        """Check if year is within valid range"""
        return self.MIN_VALID_YEAR <= year <= self.MAX_VALID_YEAR

    def expand_row(
        self,
        row: pd.Series,
        year_column: str,
        row_number: int
    ) -> Tuple[List[Dict[str, Any]], List[ValidationIssue]]:
        """
        Expand a single row with year range into multiple rows

        Args:
            row: DataFrame row to expand
            year_column: Name of column containing year data
            row_number: Original row number for issue tracking

        Returns:
            Tuple of (list of expanded row dicts, list of issues)
        """
        issues = []
        year_value = row[year_column]

        if pd.isna(year_value):
            return [row.to_dict()], issues

        years = self.parse_year_string(year_value)

        if not years:
            issues.append(ValidationIssue(
                row_number=row_number,
                part_number=str(row.get('Part Number', 'UNKNOWN')),
                issue_type=IssueType.INVALID_YEAR,
                severity=Severity.HIGH,
                field=year_column,
                description=f"Could not parse year value: '{year_value}'",
                original_value=str(year_value),
                auto_fixable=False
            ))
            return [row.to_dict()], issues

        # Create expanded rows
        expanded_rows = []
        for year in years:
            new_row = row.to_dict()
            new_row[year_column] = year
            new_row['_original_year_range'] = str(year_value)  # Track original for audit
            expanded_rows.append(new_row)

        return expanded_rows, issues

    def expand_dataframe(
        self,
        df: pd.DataFrame,
        year_column: str,
        preserve_original: bool = True
    ) -> Tuple[pd.DataFrame, List[ValidationIssue]]:
        """
        Expand all year ranges in a DataFrame

        Args:
            df: DataFrame to expand
            year_column: Column containing year data
            preserve_original: Whether to keep original year range in separate column

        Returns:
            Tuple of (expanded DataFrame, list of issues)
        """
        logger.info(f"Expanding year ranges in column '{year_column}'")
        self.stats['total_processed'] = len(df)

        all_expanded_rows = []
        all_issues = []

        for idx, row in df.iterrows():
            expanded, issues = self.expand_row(row, year_column, idx + 2)
            all_expanded_rows.extend(expanded)
            all_issues.extend(issues)

            if len(expanded) > 1:
                self.stats['rows_expanded'] += 1
                self.stats['years_generated'] += len(expanded)

        # Create new DataFrame
        expanded_df = pd.DataFrame(all_expanded_rows)

        # Optionally remove the tracking column
        if not preserve_original and '_original_year_range' in expanded_df.columns:
            expanded_df = expanded_df.drop(columns=['_original_year_range'])

        logger.info(f"Year expansion complete: {len(df)} rows -> {len(expanded_df)} rows")
        logger.info(f"  Rows expanded: {self.stats['rows_expanded']}")
        logger.info(f"  Invalid years: {self.stats['invalid_years']}")

        return expanded_df, all_issues

    def get_stats(self) -> Dict:
        """Get expansion statistics"""
        return self.stats.copy()


def detect_year_ranges(df: pd.DataFrame, year_column: str) -> Dict:
    """
    Detect and summarize year ranges in a DataFrame

    Useful for pre-analysis before expansion.

    Returns:
        Dict with statistics about year ranges
    """
    stats = {
        'total_rows': len(df),
        'rows_with_ranges': 0,
        'rows_single_year': 0,
        'rows_empty': 0,
        'range_examples': [],
        'year_distribution': {}
    }

    for idx, row in df.iterrows():
        year_val = row[year_column]

        if pd.isna(year_val) or str(year_val).strip() == '':
            stats['rows_empty'] += 1
        elif '-' in str(year_val) or ',' in str(year_val):
            stats['rows_with_ranges'] += 1
            if len(stats['range_examples']) < 10:
                stats['range_examples'].append(str(year_val))
        else:
            stats['rows_single_year'] += 1

            # Track year distribution
            try:
                year = int(float(year_val))
                decade = (year // 10) * 10
                stats['year_distribution'][f"{decade}s"] = \
                    stats['year_distribution'].get(f"{decade}s", 0) + 1
            except (ValueError, TypeError):
                pass

    return stats
