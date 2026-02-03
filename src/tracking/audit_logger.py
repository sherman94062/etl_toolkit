"""
Audit Logger
============

Log all processing decisions for compliance and troubleshooting.
"""

import json
from pathlib import Path
from typing import Dict, List, Optional, Any
from datetime import datetime
from dataclasses import dataclass, asdict
import logging

from ..utils.logging_config import get_logger

logger = get_logger(__name__)


@dataclass
class AuditEntry:
    """Represents a single audit log entry"""
    timestamp: str
    action: str
    category: str
    details: Dict[str, Any]
    user: str = "system"
    source_file: Optional[str] = None
    row_number: Optional[int] = None
    part_number: Optional[str] = None


class AuditLogger:
    """
    Log all processing decisions for audit trail

    Categories:
    - INGEST: File loading operations
    - CLEAN: Data cleaning/standardization
    - MAP: Reference data mapping
    - VALIDATE: Validation operations
    - EXPORT: Data export operations
    - DECISION: Manual decisions/overrides
    """

    def __init__(self, project_name: str, log_dir: Optional[str] = None):
        """
        Initialize the audit logger

        Args:
            project_name: Name of the project
            log_dir: Directory for audit logs
        """
        self.project_name = project_name
        self.log_dir = Path(log_dir) if log_dir else Path.cwd() / 'audit_logs'
        self.log_dir.mkdir(parents=True, exist_ok=True)

        self.entries: List[AuditEntry] = []
        self.session_id = datetime.now().strftime('%Y%m%d_%H%M%S')

        # Create session log file
        self.log_file = self.log_dir / f"{project_name}_{self.session_id}.jsonl"

        logger.info(f"Audit logging to: {self.log_file}")

    def log(
        self,
        action: str,
        category: str,
        details: Dict[str, Any],
        source_file: Optional[str] = None,
        row_number: Optional[int] = None,
        part_number: Optional[str] = None,
        user: str = "system"
    ):
        """
        Log an audit entry

        Args:
            action: Description of the action
            category: Category (INGEST, CLEAN, MAP, VALIDATE, EXPORT, DECISION)
            details: Additional details as dict
            source_file: Source file being processed
            row_number: Row number if applicable
            part_number: Part number if applicable
            user: User or system performing action
        """
        entry = AuditEntry(
            timestamp=datetime.now().isoformat(),
            action=action,
            category=category,
            details=details,
            user=user,
            source_file=source_file,
            row_number=row_number,
            part_number=part_number
        )

        self.entries.append(entry)

        # Write to file immediately (append mode)
        with open(self.log_file, 'a') as f:
            f.write(json.dumps(asdict(entry)) + '\n')

    def log_ingest(self, file_path: str, details: Dict):
        """Log a file ingestion"""
        self.log(
            action="File ingested",
            category="INGEST",
            details=details,
            source_file=file_path
        )

    def log_clean(
        self,
        action: str,
        details: Dict,
        source_file: str = None,
        row_number: int = None,
        part_number: str = None
    ):
        """Log a cleaning operation"""
        self.log(
            action=action,
            category="CLEAN",
            details=details,
            source_file=source_file,
            row_number=row_number,
            part_number=part_number
        )

    def log_map(
        self,
        action: str,
        details: Dict,
        row_number: int = None,
        part_number: str = None
    ):
        """Log a mapping operation"""
        self.log(
            action=action,
            category="MAP",
            details=details,
            row_number=row_number,
            part_number=part_number
        )

    def log_validate(self, action: str, details: Dict):
        """Log a validation operation"""
        self.log(
            action=action,
            category="VALIDATE",
            details=details
        )

    def log_export(self, file_path: str, details: Dict):
        """Log an export operation"""
        self.log(
            action="Data exported",
            category="EXPORT",
            details=details,
            source_file=file_path
        )

    def log_decision(
        self,
        decision: str,
        rationale: str,
        details: Dict,
        user: str = "operator"
    ):
        """Log a manual decision"""
        self.log(
            action=decision,
            category="DECISION",
            details={**details, 'rationale': rationale},
            user=user
        )

    def get_entries(
        self,
        category: Optional[str] = None,
        start_time: Optional[datetime] = None,
        end_time: Optional[datetime] = None
    ) -> List[AuditEntry]:
        """Get filtered audit entries"""
        filtered = self.entries

        if category:
            filtered = [e for e in filtered if e.category == category]

        if start_time:
            filtered = [e for e in filtered
                       if datetime.fromisoformat(e.timestamp) >= start_time]

        if end_time:
            filtered = [e for e in filtered
                       if datetime.fromisoformat(e.timestamp) <= end_time]

        return filtered

    def get_summary(self) -> Dict:
        """Get summary of audit entries"""
        categories = {}
        for entry in self.entries:
            categories[entry.category] = categories.get(entry.category, 0) + 1

        return {
            'session_id': self.session_id,
            'total_entries': len(self.entries),
            'by_category': categories,
            'start_time': self.entries[0].timestamp if self.entries else None,
            'end_time': self.entries[-1].timestamp if self.entries else None
        }

    def generate_audit_report(self, output_path: str) -> str:
        """Generate audit report"""
        summary = self.get_summary()

        report = f"""# Audit Report

**Project:** {self.project_name}
**Session:** {self.session_id}
**Generated:** {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}

---

## Summary

| Metric | Value |
|--------|-------|
| Total Entries | {summary['total_entries']} |
| Start Time | {summary['start_time']} |
| End Time | {summary['end_time']} |

### Entries by Category

| Category | Count |
|----------|-------|
"""
        for category, count in summary.get('by_category', {}).items():
            report += f"| {category} | {count} |\n"

        # Recent entries
        report += """
---

## Recent Activity (Last 50 Entries)

| Time | Category | Action |
|------|----------|--------|
"""
        for entry in self.entries[-50:]:
            time_str = entry.timestamp.split('T')[1].split('.')[0]
            action_short = entry.action[:50] + '...' if len(entry.action) > 50 else entry.action
            report += f"| {time_str} | {entry.category} | {action_short} |\n"

        # Decisions
        decisions = [e for e in self.entries if e.category == 'DECISION']
        if decisions:
            report += """
---

## Manual Decisions

| Time | Decision | Rationale |
|------|----------|-----------|
"""
            for entry in decisions:
                time_str = entry.timestamp.split('T')[1].split('.')[0]
                rationale = entry.details.get('rationale', '-')[:50]
                report += f"| {time_str} | {entry.action} | {rationale} |\n"

        with open(output_path, 'w') as f:
            f.write(report)

        logger.info(f"Audit report saved to: {output_path}")
        return output_path

    def load_session(self, log_file: str) -> List[AuditEntry]:
        """Load entries from a previous session"""
        entries = []

        with open(log_file, 'r') as f:
            for line in f:
                if line.strip():
                    data = json.loads(line)
                    entries.append(AuditEntry(**data))

        return entries
