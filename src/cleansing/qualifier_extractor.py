"""
Qualifier Extractor
===================

Extract structured qualifiers from free-text notes fields.
Maps extracted qualifiers to Qdb codes when possible.
"""

import pandas as pd
from typing import Dict, List, Optional, Tuple
import re
from dataclasses import dataclass, field

from ..utils.logging_config import get_logger
from ..utils.models import ValidationIssue, Severity, IssueType

logger = get_logger(__name__)


@dataclass
class Qualifier:
    """Represents an extracted qualifier"""
    text: str  # Original matched text
    qualifier_type: str  # e.g., "drive_type", "package", "body_style"
    standardized: str  # Standardized qualifier text
    qdb_code: Optional[str] = None  # Qdb code if known
    confidence: float = 1.0
    needs_review: bool = False


@dataclass
class ExtractionResult:
    """Result of qualifier extraction from a single notes field"""
    original_text: str
    qualifiers: List[Qualifier] = field(default_factory=list)
    remaining_text: str = ""  # Text not matched by any pattern
    has_exclusions: bool = False  # Contains "without", "except", etc.


class QualifierExtractor:
    """
    Extract qualifiers from notes/comments fields

    Converts free-text like:
    "4WD only, not for vehicles with HD package"

    To structured qualifiers:
    - Qdb:1234 "4WD Only"
    - Qdb:5678 "Without Heavy Duty Package"
    """

    # Qualifier patterns organized by type
    QUALIFIER_PATTERNS = {
        'drive_type': [
            (r'\b4\s*[Xx×]\s*4\b|\b4[Ww][Dd]\b|\b[Ff]our\s*[Ww]heel\s*[Dd]rive\b',
             '4WD', 'QDB_DRIVE_4WD'),
            (r'\b[Aa][Ww][Dd]\b|\b[Aa]ll\s*[Ww]heel\s*[Dd]rive\b',
             'AWD', 'QDB_DRIVE_AWD'),
            (r'\b2\s*[Xx×]\s*4\b|\b2[Ww][Dd]\b|\b[Tt]wo\s*[Ww]heel\s*[Dd]rive\b',
             '2WD', 'QDB_DRIVE_2WD'),
            (r'\b[Rr][Ww][Dd]\b|\b[Rr]ear\s*[Ww]heel\s*[Dd]rive\b',
             'RWD', 'QDB_DRIVE_RWD'),
            (r'\b[Ff][Ww][Dd]\b|\b[Ff]ront\s*[Ww]heel\s*[Dd]rive\b',
             'FWD', 'QDB_DRIVE_FWD'),
        ],

        'cab_type': [
            (r'\b[Rr]eg(?:ular)?\s*[Cc]ab\b', 'Regular Cab', 'QDB_CAB_REGULAR'),
            (r'\b[Ee]xt(?:ended)?\s*[Cc]ab\b', 'Extended Cab', 'QDB_CAB_EXTENDED'),
            (r'\b[Cc]rew\s*[Cc]ab\b', 'Crew Cab', 'QDB_CAB_CREW'),
            (r'\b[Dd]ouble\s*[Cc]ab\b', 'Double Cab', 'QDB_CAB_DOUBLE'),
            (r'\b[Qq]uad\s*[Cc]ab\b', 'Quad Cab', 'QDB_CAB_QUAD'),
            (r'\b[Kk]ing\s*[Cc]ab\b', 'King Cab', 'QDB_CAB_KING'),
            (r'\b[Ss]uper\s*[Cc]ab\b', 'SuperCab', 'QDB_CAB_SUPER'),
            (r'\b[Ss]uper\s*[Cc]rew\b', 'SuperCrew', 'QDB_CAB_SUPERCREW'),
        ],

        'bed_length': [
            (r'\b[Ss]hort\s*[Bb]ed\b|\b5[\.\']?\s*(?:ft|foot)\s*[Bb]ed\b',
             'Short Bed', 'QDB_BED_SHORT'),
            (r'\b[Ss]tandard\s*[Bb]ed\b|\b6[\.\']?\s*(?:ft|foot)\s*[Bb]ed\b',
             'Standard Bed', 'QDB_BED_STANDARD'),
            (r'\b[Ll]ong\s*[Bb]ed\b|\b8[\.\']?\s*(?:ft|foot)\s*[Bb]ed\b',
             'Long Bed', 'QDB_BED_LONG'),
        ],

        'package': [
            (r'\b[Hh](?:eavy\s*)?[Dd](?:uty)?\s*[Pp](?:a?c?)?k(?:a?ge?)?\b',
             'Heavy Duty Package', 'QDB_PKG_HEAVY_DUTY'),
            (r'\b[Tt]ow(?:ing)?\s*[Pp](?:a?c?)?k(?:a?ge?)?\b',
             'Towing Package', 'QDB_PKG_TOWING'),
            (r'\b[Ss]port\s*[Pp](?:a?c?)?k(?:a?ge?)?\b',
             'Sport Package', 'QDB_PKG_SPORT'),
            (r'\b[Ll]uxury\s*[Pp](?:a?c?)?k(?:a?ge?)?\b',
             'Luxury Package', 'QDB_PKG_LUXURY'),
            (r'\b[Oo]ff[\s-]?[Rr]oad\s*[Pp](?:a?c?)?k(?:a?ge?)?\b',
             'Off-Road Package', 'QDB_PKG_OFFROAD'),
            (r'\b[Aa]ppearance\s*[Pp](?:a?c?)?k(?:a?ge?)?\b',
             'Appearance Package', 'QDB_PKG_APPEARANCE'),
            (r'\b[Pp]remium\s*[Pp](?:a?c?)?k(?:a?ge?)?\b',
             'Premium Package', 'QDB_PKG_PREMIUM'),
            (r'\b[Tt]ech(?:nology)?\s*[Pp](?:a?c?)?k(?:a?ge?)?\b',
             'Technology Package', 'QDB_PKG_TECHNOLOGY'),
        ],

        'suspension': [
            (r'\b[Aa]ir\s*[Ss]usp(?:ension)?\b',
             'Air Suspension', 'QDB_SUSP_AIR'),
            (r'\b[Ss]tandard\s*[Ss]usp(?:ension)?\b',
             'Standard Suspension', 'QDB_SUSP_STANDARD'),
            (r'\b[Hh]eavy[\s-]?[Dd]uty\s*[Ss]usp(?:ension)?\b',
             'Heavy Duty Suspension', 'QDB_SUSP_HD'),
            (r'\b[Ss]port\s*[Ss]usp(?:ension)?\b',
             'Sport Suspension', 'QDB_SUSP_SPORT'),
            (r'\b[Aa]daptive\s*[Ss]usp(?:ension)?\b',
             'Adaptive Suspension', 'QDB_SUSP_ADAPTIVE'),
        ],

        'body_style': [
            (r'\b[Ss]edan\b', 'Sedan', 'QDB_BODY_SEDAN'),
            (r'\b[Cc]oupe\b', 'Coupe', 'QDB_BODY_COUPE'),
            (r'\b[Hh]atchback\b', 'Hatchback', 'QDB_BODY_HATCHBACK'),
            (r'\b[Ww]agon\b|\b[Ss]tation\s*[Ww]agon\b',
             'Wagon', 'QDB_BODY_WAGON'),
            (r'\b[Cc]onvertible\b', 'Convertible', 'QDB_BODY_CONVERTIBLE'),
            (r'\b[Pp]ickup\b|\b[Tt]ruck\b', 'Pickup', 'QDB_BODY_PICKUP'),
            (r'\b[Ss][Uu][Vv]\b', 'SUV', 'QDB_BODY_SUV'),
            (r'\b[Vv]an\b', 'Van', 'QDB_BODY_VAN'),
            (r'\b[Cc]argo\s*[Vv]an\b', 'Cargo Van', 'QDB_BODY_CARGO_VAN'),
        ],

        'transmission': [
            (r'\b[Aa]uto(?:matic)?\s*[Tt]rans(?:mission)?\b',
             'Automatic', 'QDB_TRANS_AUTO'),
            (r'\b[Mm]anual\s*[Tt]rans(?:mission)?\b|\b[Ss]tick\b',
             'Manual', 'QDB_TRANS_MANUAL'),
            (r'\b[Cc][Vv][Tt]\b', 'CVT', 'QDB_TRANS_CVT'),
            (r'\b[Dd]ual[\s-]?[Cc]lutch\b|\b[Dd][Cc][Tt]\b',
             'Dual Clutch', 'QDB_TRANS_DCT'),
        ],

        'engine_position': [
            (r'\b[Ff]ront[\s-]?[Mm]ount(?:ed)?\b',
             'Front Engine', 'QDB_ENG_FRONT'),
            (r'\b[Rr]ear[\s-]?[Mm]ount(?:ed)?\b|\b[Mm]id[\s-]?[Ee]ngine\b',
             'Rear/Mid Engine', 'QDB_ENG_REAR'),
        ],

        'market': [
            (r'\b[Uu][Ss]\s*[Mm]arket\b|\b[Nn]orth\s*[Aa]mer(?:ica)?n?\b',
             'US Market', 'QDB_MKT_US'),
            (r'\b[Cc]anadian?\s*[Mm]arket\b', 'Canada', 'QDB_MKT_CANADA'),
            (r'\b[Ee]uro(?:pe)?an?\s*[Mm]arket\b', 'Europe', 'QDB_MKT_EUROPE'),
        ],
    }

    # Exclusion/inclusion patterns (with/without)
    EXCLUSION_PATTERNS = [
        (r'\b[Ww]ithout\s+(.+?)(?:,|;|$)', 'without'),
        (r'\b[Ww]/[Oo]\s+(.+?)(?:,|;|$)', 'without'),
        (r'\b[Ee]xcept(?:ing)?\s+(.+?)(?:,|;|$)', 'without'),
        (r'\b[Nn]ot\s+(?:for|with)\s+(.+?)(?:,|;|$)', 'without'),
        (r'\b[Ee]xclud(?:es?|ing)\s+(.+?)(?:,|;|$)', 'without'),
    ]

    INCLUSION_PATTERNS = [
        (r'\b[Ww]ith\s+(.+?)(?:,|;|$)', 'with'),
        (r'\b[Ww]/\s+(.+?)(?:,|;|$)', 'with'),
        (r'\b[Oo]nly\s+(?:for\s+)?(.+?)(?:,|;|$)', 'only'),
        (r'\b[Rr]equires\s+(.+?)(?:,|;|$)', 'with'),
        (r'\b[Ii]nclud(?:es?|ing)\s+(.+?)(?:,|;|$)', 'with'),
    ]

    def __init__(self, custom_patterns: Optional[Dict] = None):
        """
        Initialize the qualifier extractor

        Args:
            custom_patterns: Additional custom patterns to add
        """
        self.patterns = self.QUALIFIER_PATTERNS.copy()
        if custom_patterns:
            for category, patterns in custom_patterns.items():
                if category in self.patterns:
                    self.patterns[category].extend(patterns)
                else:
                    self.patterns[category] = patterns

        self.stats = {
            'total_processed': 0,
            'with_qualifiers': 0,
            'total_qualifiers': 0,
            'needs_review': 0
        }

        self.unknown_qualifiers: List[str] = []

    def extract(self, notes: str) -> ExtractionResult:
        """
        Extract qualifiers from a notes/comments field

        Args:
            notes: Free-text notes to parse

        Returns:
            ExtractionResult with extracted qualifiers
        """
        self.stats['total_processed'] += 1

        if pd.isna(notes) or str(notes).strip() == '':
            return ExtractionResult(original_text='')

        notes = str(notes).strip()
        result = ExtractionResult(original_text=notes)
        matched_spans = []

        # Extract standard qualifiers
        for category, patterns in self.patterns.items():
            for pattern, standardized, qdb_code in patterns:
                for match in re.finditer(pattern, notes, re.IGNORECASE):
                    qualifier = Qualifier(
                        text=match.group(0),
                        qualifier_type=category,
                        standardized=standardized,
                        qdb_code=qdb_code,
                        confidence=1.0
                    )
                    result.qualifiers.append(qualifier)
                    matched_spans.append((match.start(), match.end()))

        # Check for exclusion patterns
        for pattern, prefix in self.EXCLUSION_PATTERNS:
            for match in re.finditer(pattern, notes, re.IGNORECASE):
                result.has_exclusions = True
                content = match.group(1).strip()

                # Try to identify what's being excluded
                sub_qualifier = self._identify_qualifier_in_text(content)
                if sub_qualifier:
                    sub_qualifier.text = f"Without {sub_qualifier.text}"
                    sub_qualifier.standardized = f"Without {sub_qualifier.standardized}"
                    sub_qualifier.qdb_code = None  # Need to look up "without" version
                    sub_qualifier.needs_review = True
                    result.qualifiers.append(sub_qualifier)
                else:
                    # Unknown exclusion - flag for review
                    result.qualifiers.append(Qualifier(
                        text=match.group(0),
                        qualifier_type='exclusion',
                        standardized=f"Without {content}",
                        confidence=0.5,
                        needs_review=True
                    ))
                    self.unknown_qualifiers.append(f"Without: {content}")

                matched_spans.append((match.start(), match.end()))

        # Check for inclusion patterns
        for pattern, prefix in self.INCLUSION_PATTERNS:
            for match in re.finditer(pattern, notes, re.IGNORECASE):
                content = match.group(1).strip()

                sub_qualifier = self._identify_qualifier_in_text(content)
                if sub_qualifier:
                    if prefix == 'only':
                        sub_qualifier.text = f"{sub_qualifier.text} Only"
                        sub_qualifier.standardized = f"{sub_qualifier.standardized} Only"
                    result.qualifiers.append(sub_qualifier)
                else:
                    # Unknown inclusion - flag for review
                    result.qualifiers.append(Qualifier(
                        text=match.group(0),
                        qualifier_type='inclusion',
                        standardized=f"With {content}",
                        confidence=0.5,
                        needs_review=True
                    ))
                    self.unknown_qualifiers.append(f"With: {content}")

                matched_spans.append((match.start(), match.end()))

        # Calculate remaining text
        result.remaining_text = self._get_remaining_text(notes, matched_spans)

        # Update stats
        if result.qualifiers:
            self.stats['with_qualifiers'] += 1
            self.stats['total_qualifiers'] += len(result.qualifiers)
            self.stats['needs_review'] += len([q for q in result.qualifiers if q.needs_review])

        return result

    def _identify_qualifier_in_text(self, text: str) -> Optional[Qualifier]:
        """Try to identify a qualifier within a text snippet"""
        for category, patterns in self.patterns.items():
            for pattern, standardized, qdb_code in patterns:
                if re.search(pattern, text, re.IGNORECASE):
                    return Qualifier(
                        text=text,
                        qualifier_type=category,
                        standardized=standardized,
                        qdb_code=qdb_code,
                        confidence=0.8
                    )
        return None

    def _get_remaining_text(self, text: str, matched_spans: List[Tuple[int, int]]) -> str:
        """Get text that wasn't matched by any pattern"""
        if not matched_spans:
            return text

        # Sort spans by start position
        spans = sorted(matched_spans, key=lambda x: x[0])

        # Merge overlapping spans
        merged = []
        for span in spans:
            if merged and span[0] <= merged[-1][1]:
                merged[-1] = (merged[-1][0], max(merged[-1][1], span[1]))
            else:
                merged.append(span)

        # Get unmatched portions
        remaining_parts = []
        last_end = 0
        for start, end in merged:
            if start > last_end:
                remaining_parts.append(text[last_end:start])
            last_end = end
        if last_end < len(text):
            remaining_parts.append(text[last_end:])

        remaining = ' '.join(remaining_parts)
        # Clean up
        remaining = re.sub(r'\s+', ' ', remaining)
        remaining = re.sub(r'[,;]\s*[,;]', ',', remaining)
        remaining = remaining.strip(' ,;')

        return remaining

    def extract_column(
        self,
        df: pd.DataFrame,
        column: str,
        add_qualifier_columns: bool = True
    ) -> Tuple[pd.DataFrame, List[ValidationIssue]]:
        """
        Extract qualifiers from an entire column

        Args:
            df: DataFrame to process
            column: Column containing notes
            add_qualifier_columns: Whether to add parsed qualifier columns

        Returns:
            Tuple of (modified DataFrame, list of issues)
        """
        logger.info(f"Extracting qualifiers from column '{column}'")

        df = df.copy()
        issues = []
        extractions = []

        for idx, row in df.iterrows():
            result = self.extract(row[column])
            extractions.append(result)

            # Create issues for qualifiers needing review
            for qualifier in result.qualifiers:
                if qualifier.needs_review:
                    issues.append(ValidationIssue(
                        row_number=idx + 2,
                        part_number=str(row.get('Part Number', 'UNKNOWN')),
                        issue_type=IssueType.MISSING_QUALIFIER,
                        severity=Severity.MEDIUM,
                        field=column,
                        description=f"Qualifier needs Qdb mapping: '{qualifier.standardized}'",
                        original_value=qualifier.text,
                        auto_fixable=False
                    ))

        # Add parsed columns
        if add_qualifier_columns:
            df['Qualifiers_Extracted'] = [
                ', '.join([q.standardized for q in e.qualifiers]) if e.qualifiers else None
                for e in extractions
            ]
            df['Qualifiers_Count'] = [len(e.qualifiers) for e in extractions]
            df['Qualifiers_NeedReview'] = [
                any(q.needs_review for q in e.qualifiers) for e in extractions
            ]
            df['Notes_Remaining'] = [e.remaining_text or None for e in extractions]

        logger.info(f"Qualifier extraction complete:")
        logger.info(f"  Records with qualifiers: {self.stats['with_qualifiers']}")
        logger.info(f"  Total qualifiers found: {self.stats['total_qualifiers']}")
        logger.info(f"  Needing review: {self.stats['needs_review']}")

        return df, issues

    def get_unknown_qualifiers(self) -> List[str]:
        """Get list of qualifiers that couldn't be fully mapped"""
        return list(set(self.unknown_qualifiers))

    def get_stats(self) -> Dict:
        """Get extraction statistics"""
        return self.stats.copy()
