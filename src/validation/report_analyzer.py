"""
Validation Report Analyzer
==========================

Analyze validation reports from PIM systems and generate actionable insights.
Replaces manual Excel pivot table analysis.
"""

import pandas as pd
from typing import Dict, List, Optional, Tuple, Any
from collections import defaultdict, Counter
from dataclasses import dataclass

from ..utils.logging_config import get_logger
from ..utils.models import Severity

logger = get_logger(__name__)


@dataclass
class IssuePriority:
    """Prioritized issue for action"""
    priority_rank: int
    issue_type: str
    count: int
    severity: str
    affected_parts: int
    recommendation: str
    estimated_fix_time: str


class ValidationReportAnalyzer:
    """
    Analyze validation reports from PIM/ACES validators

    Features:
    - Automatic error categorization
    - Pattern detection across errors
    - Priority ranking for fix order
    - Root cause analysis suggestions
    - Fix time estimation
    """

    # Known error patterns and their typical causes
    ERROR_PATTERNS = {
        'INVALID_BASEVEHICLE': {
            'causes': [
                'Vehicle not in current VCdb version',
                'Typo in Year/Make/Model',
                'Using superseded BaseVehicle ID'
            ],
            'fix_suggestion': 'Verify vehicle exists in VCdb and update mapping',
            'fix_time_per_record': 2  # minutes
        },
        'DUPLICATE_APPLICATION': {
            'causes': [
                'Same application entered multiple times',
                'Year range expansion created duplicates',
                'Qualifier differences not captured'
            ],
            'fix_suggestion': 'Remove duplicate rows or add differentiating qualifiers',
            'fix_time_per_record': 1
        },
        'OVERLAPPING_APPLICATION': {
            'causes': [
                'Superset/subset vehicle coverage',
                'Missing qualifiers to differentiate',
                'Data from multiple sources merged incorrectly'
            ],
            'fix_suggestion': 'Add qualifiers or consolidate applications',
            'fix_time_per_record': 3
        },
        'INVALID_QUALIFIER': {
            'causes': [
                'Qualifier text not in Qdb',
                'Misspelled qualifier',
                'Using outdated qualifier code'
            ],
            'fix_suggestion': 'Map to valid Qdb qualifier or remove',
            'fix_time_per_record': 2
        },
        'MISSING_REQUIRED_FIELD': {
            'causes': [
                'Source data incomplete',
                'Mapping failed for this field',
                'Column name not recognized'
            ],
            'fix_suggestion': 'Fill in missing data or fix column mapping',
            'fix_time_per_record': 1
        },
        'NO_VCDB_MATCH': {
            'causes': [
                'Non-standard vehicle name',
                'Very old or specialty vehicle',
                'Make/Model not in VCdb'
            ],
            'fix_suggestion': 'Manual VCdb lookup or verify vehicle info with customer',
            'fix_time_per_record': 5
        },
    }

    def __init__(self):
        self.report_data: Optional[pd.DataFrame] = None
        self.analysis: Dict[str, Any] = {}

    def load_report(
        self,
        file_path: str = None,
        df: pd.DataFrame = None
    ) -> pd.DataFrame:
        """
        Load a validation report

        Args:
            file_path: Path to validation report Excel/CSV
            df: DataFrame with validation data

        Returns:
            Loaded DataFrame
        """
        if df is not None:
            self.report_data = df
        elif file_path:
            if file_path.endswith('.csv'):
                self.report_data = pd.read_csv(file_path)
            else:
                self.report_data = pd.read_excel(file_path)
        else:
            raise ValueError("Must provide either file_path or df")

        logger.info(f"Loaded validation report: {len(self.report_data)} issues")
        return self.report_data

    def analyze(self) -> Dict[str, Any]:
        """
        Perform comprehensive analysis of the validation report

        Returns:
            Dict with analysis results
        """
        if self.report_data is None:
            raise ValueError("No report data loaded. Call load_report first.")

        logger.info("Analyzing validation report...")

        self.analysis = {
            'summary': self._generate_summary(),
            'by_issue_type': self._analyze_by_issue_type(),
            'by_severity': self._analyze_by_severity(),
            'by_part': self._analyze_by_part(),
            'patterns': self._detect_patterns(),
            'priorities': self._generate_priorities(),
            'root_causes': self._suggest_root_causes(),
            'time_estimate': self._estimate_fix_time()
        }

        return self.analysis

    def _generate_summary(self) -> Dict:
        """Generate overall summary statistics"""
        df = self.report_data

        summary = {
            'total_issues': len(df),
            'unique_parts_affected': 0,
            'unique_vehicles_affected': 0,
        }

        # Count unique parts
        part_cols = ['Part Number', 'PartNumber', 'part_number']
        for col in part_cols:
            if col in df.columns:
                summary['unique_parts_affected'] = df[col].nunique()
                break

        # Count unique vehicles
        vehicle_cols = ['BaseVehicleID', 'BaseVehicle', 'Vehicle']
        for col in vehicle_cols:
            if col in df.columns:
                summary['unique_vehicles_affected'] = df[col].nunique()
                break

        return summary

    def _analyze_by_issue_type(self) -> Dict[str, Dict]:
        """Analyze issues grouped by type"""
        df = self.report_data

        # Find issue type column
        type_col = None
        for col in ['Issue Type', 'IssueType', 'issue_type', 'Error Type', 'ErrorType']:
            if col in df.columns:
                type_col = col
                break

        if type_col is None:
            return {}

        by_type = {}
        for issue_type, group in df.groupby(type_col):
            by_type[str(issue_type)] = {
                'count': len(group),
                'percentage': len(group) / len(df) * 100,
                'sample_records': group.head(3).to_dict('records')
            }

        return by_type

    def _analyze_by_severity(self) -> Dict[str, int]:
        """Analyze issues by severity"""
        df = self.report_data

        sev_col = None
        for col in ['Severity', 'severity', 'Priority', 'Level']:
            if col in df.columns:
                sev_col = col
                break

        if sev_col is None:
            return {}

        return df[sev_col].value_counts().to_dict()

    def _analyze_by_part(self) -> Dict:
        """Analyze issues by part number"""
        df = self.report_data

        part_col = None
        for col in ['Part Number', 'PartNumber', 'part_number']:
            if col in df.columns:
                part_col = col
                break

        if part_col is None:
            return {}

        # Find parts with most issues
        part_counts = df[part_col].value_counts()

        return {
            'parts_with_most_issues': part_counts.head(20).to_dict(),
            'parts_with_single_issue': int((part_counts == 1).sum()),
            'parts_with_multiple_issues': int((part_counts > 1).sum())
        }

    def _detect_patterns(self) -> List[Dict]:
        """Detect patterns across errors"""
        df = self.report_data
        patterns = []

        # Look for patterns by vehicle
        if 'Make' in df.columns:
            make_issues = df.groupby('Make').size()
            top_makes = make_issues.nlargest(5)
            if len(top_makes) > 0 and top_makes.iloc[0] > len(df) * 0.2:
                patterns.append({
                    'pattern': 'Make-specific issues',
                    'description': f"High concentration of issues for: {top_makes.index[0]}",
                    'affected_count': int(top_makes.iloc[0]),
                    'recommendation': f"Review all {top_makes.index[0]} data for systematic issues"
                })

        # Look for patterns by year
        year_cols = [c for c in df.columns if 'year' in c.lower()]
        for col in year_cols:
            if df[col].dtype in ['int64', 'float64']:
                year_issues = df.groupby(col).size()
                if len(year_issues) > 0:
                    top_years = year_issues.nlargest(3)
                    if top_years.iloc[0] > len(df) * 0.15:
                        patterns.append({
                            'pattern': 'Year-specific issues',
                            'description': f"High concentration of issues for year: {int(top_years.index[0])}",
                            'affected_count': int(top_years.iloc[0]),
                            'recommendation': "Check if VCdb coverage exists for this year range"
                        })

        # Look for description patterns
        desc_cols = ['Description', 'description', 'Error Description']
        for col in desc_cols:
            if col in df.columns:
                # Find common substrings in descriptions
                desc_words = Counter()
                for desc in df[col].dropna():
                    words = str(desc).lower().split()
                    desc_words.update(words)

                # Find significant common words
                for word, count in desc_words.most_common(10):
                    if count > len(df) * 0.3 and len(word) > 4:
                        patterns.append({
                            'pattern': 'Common error term',
                            'description': f"'{word}' appears in {count} errors",
                            'affected_count': count,
                            'recommendation': f"Investigate systematic '{word}' issues"
                        })

        return patterns

    def _generate_priorities(self) -> List[IssuePriority]:
        """Generate prioritized list of issues to fix"""
        df = self.report_data
        priorities = []

        # Get issue type column
        type_col = None
        for col in ['Issue Type', 'IssueType', 'issue_type', 'Error Type']:
            if col in df.columns:
                type_col = col
                break

        if type_col is None:
            return priorities

        # Get severity column
        sev_col = None
        for col in ['Severity', 'severity', 'Priority']:
            if col in df.columns:
                sev_col = col
                break

        # Group and prioritize
        for issue_type, group in df.groupby(type_col):
            issue_type_str = str(issue_type)

            # Determine severity
            if sev_col and sev_col in group.columns:
                severity = group[sev_col].mode().iloc[0] if len(group[sev_col].mode()) > 0 else 'MEDIUM'
            else:
                severity = 'MEDIUM'

            # Get pattern info if available
            pattern_info = self.ERROR_PATTERNS.get(issue_type_str, {})

            # Count affected parts
            part_col = None
            for col in ['Part Number', 'PartNumber', 'part_number']:
                if col in group.columns:
                    part_col = col
                    break
            affected_parts = group[part_col].nunique() if part_col else len(group)

            # Calculate priority score (lower = higher priority)
            severity_weights = {'CRITICAL': 0, 'HIGH': 1, 'MEDIUM': 2, 'LOW': 3}
            sev_weight = severity_weights.get(str(severity).upper(), 2)
            priority_score = sev_weight * 1000 - len(group)  # Prioritize by severity, then count

            # Estimate fix time
            fix_time_per_record = pattern_info.get('fix_time_per_record', 2)
            total_minutes = len(group) * fix_time_per_record
            if total_minutes < 60:
                time_estimate = f"{total_minutes} minutes"
            else:
                time_estimate = f"{total_minutes / 60:.1f} hours"

            priorities.append(IssuePriority(
                priority_rank=0,  # Will be set after sorting
                issue_type=issue_type_str,
                count=len(group),
                severity=str(severity),
                affected_parts=affected_parts,
                recommendation=pattern_info.get('fix_suggestion', 'Review and fix manually'),
                estimated_fix_time=time_estimate
            ))

        # Sort by priority score and assign ranks
        priorities.sort(key=lambda x: (
            {'CRITICAL': 0, 'HIGH': 1, 'MEDIUM': 2, 'LOW': 3}.get(x.severity, 2),
            -x.count
        ))

        for i, priority in enumerate(priorities):
            priority.priority_rank = i + 1

        return priorities

    def _suggest_root_causes(self) -> List[Dict]:
        """Suggest root causes based on error patterns"""
        suggestions = []

        for issue_type, info in self.analysis.get('by_issue_type', {}).items():
            if issue_type in self.ERROR_PATTERNS:
                pattern_info = self.ERROR_PATTERNS[issue_type]
                suggestions.append({
                    'issue_type': issue_type,
                    'count': info['count'],
                    'likely_causes': pattern_info['causes'],
                    'recommended_action': pattern_info['fix_suggestion']
                })

        return suggestions

    def _estimate_fix_time(self) -> Dict:
        """Estimate total time to fix all issues"""
        total_minutes = 0

        for issue_type, info in self.analysis.get('by_issue_type', {}).items():
            pattern_info = self.ERROR_PATTERNS.get(issue_type, {})
            time_per_record = pattern_info.get('fix_time_per_record', 2)
            total_minutes += info['count'] * time_per_record

        return {
            'total_minutes': total_minutes,
            'total_hours': total_minutes / 60,
            'formatted': f"{total_minutes // 60} hours {total_minutes % 60} minutes"
        }

    def get_high_priority_issues(self, limit: int = 50) -> pd.DataFrame:
        """
        Get highest priority issues for immediate action

        Args:
            limit: Maximum number of issues to return

        Returns:
            DataFrame of priority issues
        """
        if self.report_data is None:
            return pd.DataFrame()

        df = self.report_data

        # Sort by severity first
        sev_col = None
        for col in ['Severity', 'severity', 'Priority']:
            if col in df.columns:
                sev_col = col
                break

        if sev_col:
            severity_order = {'CRITICAL': 0, 'HIGH': 1, 'MEDIUM': 2, 'LOW': 3, 'INFO': 4}
            df = df.copy()
            df['_sev_order'] = df[sev_col].map(lambda x: severity_order.get(str(x).upper(), 5))
            df = df.sort_values('_sev_order').drop(columns=['_sev_order'])

        return df.head(limit)

    def get_issues_for_part(self, part_number: str) -> pd.DataFrame:
        """Get all issues for a specific part"""
        if self.report_data is None:
            return pd.DataFrame()

        part_col = None
        for col in ['Part Number', 'PartNumber', 'part_number']:
            if col in self.report_data.columns:
                part_col = col
                break

        if part_col is None:
            return pd.DataFrame()

        return self.report_data[self.report_data[part_col] == part_number]

    def compare_reports(
        self,
        previous_report: pd.DataFrame,
        current_report: pd.DataFrame = None
    ) -> Dict:
        """
        Compare current report with a previous report to track progress

        Args:
            previous_report: Previous validation report
            current_report: Current report (uses loaded report if not provided)

        Returns:
            Comparison statistics
        """
        if current_report is None:
            current_report = self.report_data

        if current_report is None:
            raise ValueError("No current report available")

        comparison = {
            'previous_issues': len(previous_report),
            'current_issues': len(current_report),
            'change': len(current_report) - len(previous_report),
            'change_percent': (len(current_report) - len(previous_report)) / max(len(previous_report), 1) * 100
        }

        # Compare by issue type
        prev_types = previous_report.get('Issue Type', previous_report.get('IssueType', pd.Series()))
        curr_types = current_report.get('Issue Type', current_report.get('IssueType', pd.Series()))

        if len(prev_types) > 0 and len(curr_types) > 0:
            prev_counts = prev_types.value_counts().to_dict()
            curr_counts = curr_types.value_counts().to_dict()

            all_types = set(prev_counts.keys()) | set(curr_counts.keys())
            comparison['by_type'] = {
                t: {
                    'previous': prev_counts.get(t, 0),
                    'current': curr_counts.get(t, 0),
                    'change': curr_counts.get(t, 0) - prev_counts.get(t, 0)
                }
                for t in all_types
            }

        return comparison
