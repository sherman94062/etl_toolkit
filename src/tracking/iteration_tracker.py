"""
Iteration Tracker
=================

Track multiple validation/fix cycles through to clean data.
"""

import pandas as pd
from pathlib import Path
from typing import Dict, List, Optional, Any
from datetime import datetime
from dataclasses import dataclass, field
import json
import hashlib

from ..utils.logging_config import get_logger
from ..utils.models import DataQualityReport, Severity

logger = get_logger(__name__)


@dataclass
class Iteration:
    """Represents a single validation/fix iteration"""
    iteration_number: int
    timestamp: datetime
    input_file: str
    total_records: int
    total_issues: int
    critical_issues: int
    high_issues: int
    quality_score: float
    notes: str = ""
    file_hash: str = ""
    changes_from_previous: Optional[Dict] = None


class IterationTracker:
    """
    Track progress across multiple validation/fix cycles

    Features:
    - Store iteration history
    - Compare between iterations
    - Track progress toward clean data
    - Identify recurring issues
    - Generate progress reports
    """

    def __init__(self, project_name: str, storage_dir: str = None):
        """
        Initialize the iteration tracker

        Args:
            project_name: Name of the data project
            storage_dir: Directory for storing iteration data
        """
        self.project_name = project_name
        self.storage_dir = Path(storage_dir) if storage_dir else Path.cwd() / 'iterations'
        self.storage_dir.mkdir(parents=True, exist_ok=True)

        self.iterations: List[Iteration] = []
        self.current_iteration: Optional[Iteration] = None

        # Load existing history
        self._load_history()

    def _load_history(self):
        """Load existing iteration history"""
        history_file = self.storage_dir / f"{self.project_name}_history.json"

        if history_file.exists():
            with open(history_file, 'r') as f:
                data = json.load(f)

            for item in data.get('iterations', []):
                iteration = Iteration(
                    iteration_number=item['iteration_number'],
                    timestamp=datetime.fromisoformat(item['timestamp']),
                    input_file=item['input_file'],
                    total_records=item['total_records'],
                    total_issues=item['total_issues'],
                    critical_issues=item['critical_issues'],
                    high_issues=item['high_issues'],
                    quality_score=item['quality_score'],
                    notes=item.get('notes', ''),
                    file_hash=item.get('file_hash', ''),
                    changes_from_previous=item.get('changes_from_previous')
                )
                self.iterations.append(iteration)

            logger.info(f"Loaded {len(self.iterations)} previous iterations")

    def _save_history(self):
        """Save iteration history to file"""
        history_file = self.storage_dir / f"{self.project_name}_history.json"

        data = {
            'project_name': self.project_name,
            'last_updated': datetime.now().isoformat(),
            'iterations': [
                {
                    'iteration_number': it.iteration_number,
                    'timestamp': it.timestamp.isoformat(),
                    'input_file': it.input_file,
                    'total_records': it.total_records,
                    'total_issues': it.total_issues,
                    'critical_issues': it.critical_issues,
                    'high_issues': it.high_issues,
                    'quality_score': it.quality_score,
                    'notes': it.notes,
                    'file_hash': it.file_hash,
                    'changes_from_previous': it.changes_from_previous
                }
                for it in self.iterations
            ]
        }

        with open(history_file, 'w') as f:
            json.dump(data, f, indent=2)

    def start_iteration(
        self,
        input_file: str,
        quality_report: DataQualityReport,
        notes: str = ""
    ) -> Iteration:
        """
        Start a new iteration

        Args:
            input_file: Path to input file being processed
            quality_report: Quality report from validation
            notes: Optional notes about this iteration

        Returns:
            New Iteration object
        """
        # Calculate file hash
        file_hash = self._calculate_file_hash(input_file)

        # Check if this is the same file as last iteration
        if self.iterations and self.iterations[-1].file_hash == file_hash:
            logger.warning("Input file unchanged from previous iteration")

        # Create new iteration
        iteration_number = len(self.iterations) + 1

        critical = len([i for i in quality_report.issues if i.severity == Severity.CRITICAL])
        high = len([i for i in quality_report.issues if i.severity == Severity.HIGH])

        iteration = Iteration(
            iteration_number=iteration_number,
            timestamp=datetime.now(),
            input_file=input_file,
            total_records=quality_report.total_records,
            total_issues=len(quality_report.issues),
            critical_issues=critical,
            high_issues=high,
            quality_score=quality_report.quality_score,
            notes=notes,
            file_hash=file_hash
        )

        # Calculate changes from previous
        if self.iterations:
            iteration.changes_from_previous = self._calculate_changes(
                self.iterations[-1], iteration
            )

        self.iterations.append(iteration)
        self.current_iteration = iteration
        self._save_history()

        logger.info(f"Started iteration {iteration_number}")
        logger.info(f"  Issues: {iteration.total_issues} (Critical: {critical}, High: {high})")
        logger.info(f"  Quality Score: {iteration.quality_score:.1f}%")

        return iteration

    def _calculate_file_hash(self, file_path: str) -> str:
        """Calculate MD5 hash of file for change detection"""
        try:
            with open(file_path, 'rb') as f:
                return hashlib.md5(f.read()).hexdigest()
        except Exception:
            return ""

    def _calculate_changes(self, previous: Iteration, current: Iteration) -> Dict:
        """Calculate changes between iterations"""
        return {
            'issues_change': current.total_issues - previous.total_issues,
            'issues_resolved': max(0, previous.total_issues - current.total_issues),
            'issues_new': max(0, current.total_issues - previous.total_issues),
            'critical_change': current.critical_issues - previous.critical_issues,
            'quality_change': current.quality_score - previous.quality_score,
            'records_change': current.total_records - previous.total_records
        }

    def get_progress_summary(self) -> Dict:
        """Get summary of progress across all iterations"""
        if not self.iterations:
            return {'message': 'No iterations recorded yet'}

        first = self.iterations[0]
        last = self.iterations[-1]

        summary = {
            'total_iterations': len(self.iterations),
            'started': first.timestamp.isoformat(),
            'last_updated': last.timestamp.isoformat(),
            'initial_issues': first.total_issues,
            'current_issues': last.total_issues,
            'issues_resolved': first.total_issues - last.total_issues,
            'initial_quality': first.quality_score,
            'current_quality': last.quality_score,
            'quality_improvement': last.quality_score - first.quality_score,
            'is_clean': last.critical_issues == 0 and last.total_issues == 0
        }

        # Calculate average improvement per iteration
        if len(self.iterations) > 1:
            improvements = []
            for i in range(1, len(self.iterations)):
                prev = self.iterations[i-1]
                curr = self.iterations[i]
                improvements.append(prev.total_issues - curr.total_issues)
            summary['avg_issues_resolved_per_iteration'] = sum(improvements) / len(improvements)

        return summary

    def get_iteration(self, iteration_number: int) -> Optional[Iteration]:
        """Get a specific iteration by number"""
        for it in self.iterations:
            if it.iteration_number == iteration_number:
                return it
        return None

    def compare_iterations(self, iteration_a: int, iteration_b: int) -> Dict:
        """Compare two iterations"""
        a = self.get_iteration(iteration_a)
        b = self.get_iteration(iteration_b)

        if not a or not b:
            return {'error': 'One or both iterations not found'}

        return {
            'iteration_a': iteration_a,
            'iteration_b': iteration_b,
            'issues_change': b.total_issues - a.total_issues,
            'critical_change': b.critical_issues - a.critical_issues,
            'quality_change': b.quality_score - a.quality_score,
            'records_change': b.total_records - a.total_records,
            'time_elapsed': str(b.timestamp - a.timestamp)
        }

    def generate_progress_report(self, output_path: str) -> str:
        """Generate a detailed progress report"""
        summary = self.get_progress_summary()

        report = f"""# Project Progress Report: {self.project_name}

**Generated:** {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}

---

## Summary

| Metric | Value |
|--------|-------|
| Total Iterations | {summary.get('total_iterations', 0)} |
| Initial Issues | {summary.get('initial_issues', 0)} |
| Current Issues | {summary.get('current_issues', 0)} |
| Issues Resolved | {summary.get('issues_resolved', 0)} |
| Quality Improvement | {summary.get('quality_improvement', 0):+.1f}% |
| Current Quality Score | {summary.get('current_quality', 0):.1f}% |

---

## Iteration History

| # | Date | Records | Issues | Critical | Quality |
|---|------|---------|--------|----------|---------|
"""
        for it in self.iterations:
            date_str = it.timestamp.strftime('%Y-%m-%d %H:%M')
            report += f"| {it.iteration_number} | {date_str} | {it.total_records:,} | {it.total_issues} | {it.critical_issues} | {it.quality_score:.1f}% |\n"

        # Status message
        if summary.get('is_clean', False):
            report += """
---

## 🎉 Status: CLEAN

All issues have been resolved. Data is ready for distribution.
"""
        elif summary.get('current_issues', 0) > 0:
            last = self.iterations[-1] if self.iterations else None
            if last:
                report += f"""
---

## Status: In Progress

**Remaining Issues:** {last.total_issues}
- Critical: {last.critical_issues}
- High: {last.high_issues}
- Other: {last.total_issues - last.critical_issues - last.high_issues}

### Next Steps
1. Review and fix critical issues
2. Address high priority issues
3. Submit updated file for next validation
"""

        with open(output_path, 'w') as f:
            f.write(report)

        logger.info(f"Progress report saved to: {output_path}")
        return output_path

    def estimate_remaining_iterations(self) -> Optional[int]:
        """Estimate how many more iterations to reach clean data"""
        if len(self.iterations) < 2:
            return None

        # Calculate average issues resolved per iteration
        improvements = []
        for i in range(1, len(self.iterations)):
            prev = self.iterations[i-1]
            curr = self.iterations[i]
            improvements.append(prev.total_issues - curr.total_issues)

        avg_improvement = sum(improvements) / len(improvements)

        if avg_improvement <= 0:
            return None  # Not making progress

        current_issues = self.iterations[-1].total_issues
        estimated = int(current_issues / avg_improvement) + 1

        return estimated
