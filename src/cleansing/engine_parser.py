"""
Engine Description Parser
=========================

Parse and standardize engine descriptions into VCdb-compliant format.
"""

import pandas as pd
from typing import Dict, List, Optional, Tuple
import re
from dataclasses import dataclass

from ..utils.logging_config import get_logger
from ..utils.models import ValidationIssue, Severity, IssueType

logger = get_logger(__name__)


@dataclass
class EngineInfo:
    """Parsed engine information"""
    displacement: Optional[str] = None  # e.g., "5.3L"
    displacement_liters: Optional[float] = None  # e.g., 5.3
    displacement_cc: Optional[int] = None  # e.g., 5328
    cylinder_count: Optional[int] = None  # e.g., 8
    cylinder_config: Optional[str] = None  # e.g., "V8", "I4", "H6"
    fuel_type: Optional[str] = None  # e.g., "Gas", "Diesel", "Hybrid"
    aspiration: Optional[str] = None  # e.g., "Turbo", "Supercharged", "Natural"
    block_type: Optional[str] = None  # e.g., "V", "Inline", "Flat"
    brand_name: Optional[str] = None  # e.g., "EcoBoost", "HEMI", "EcoTec3"
    raw_input: str = ""
    notes: Optional[str] = None
    confidence: float = 1.0  # How confident we are in the parse

    def to_vcdb_format(self) -> str:
        """Format as VCdb-style engine string"""
        parts = []

        if self.displacement:
            parts.append(self.displacement)

        if self.cylinder_config:
            parts.append(self.cylinder_config)

        if self.fuel_type and self.fuel_type not in ['Gas', 'Gasoline']:
            parts.append(self.fuel_type)

        if self.aspiration and self.aspiration != 'Natural':
            parts.append(self.aspiration)

        return ' '.join(parts) if parts else self.raw_input

    def to_dict(self) -> Dict:
        """Convert to dictionary"""
        return {
            'displacement': self.displacement,
            'displacement_liters': self.displacement_liters,
            'displacement_cc': self.displacement_cc,
            'cylinder_count': self.cylinder_count,
            'cylinder_config': self.cylinder_config,
            'fuel_type': self.fuel_type,
            'aspiration': self.aspiration,
            'block_type': self.block_type,
            'brand_name': self.brand_name,
            'notes': self.notes,
            'confidence': self.confidence
        }


class EngineParser:
    """
    Parse engine descriptions into structured data

    Handles various input formats:
    - "5.3L V8"
    - "5.3 V8"
    - "V8 5.3L EcoTec3"
    - "2.0L 4-Cyl Turbo"
    - "3.5L V6 EcoBoost"
    - "6.7L Diesel"
    - "5.7L HEMI V8"
    """

    # Patterns for extracting components
    DISPLACEMENT_PATTERNS = [
        # "5.3L" or "5.3 L" or "5.3"
        (r'(\d+\.?\d*)\s*[Ll](?:iter|itre|tr)?s?\b', 'liters'),
        # "5300cc" or "5300 cc"
        (r'(\d{3,5})\s*[Cc][Cc]', 'cc'),
        # Just "5.3" (assume liters if no unit)
        (r'\b(\d+\.\d+)\b(?!\s*[Cc][Cc])', 'liters'),
    ]

    CYLINDER_CONFIG_PATTERNS = [
        # V-engines: V6, V8, V10, V12
        (r'\b[Vv][-]?(\d{1,2})\b', 'V'),
        # Inline: I4, I6, L4, L6
        (r'\b[IiLl][-]?(\d)\b', 'I'),
        # Flat/Boxer: H4, H6, Flat-4, Flat-6, Boxer
        (r'\b[Hh][-]?(\d)\b', 'H'),
        (r'\b[Ff]lat[-\s]?(\d)\b', 'H'),
        (r'\b[Bb]oxer[-\s]?(\d)\b', 'H'),
        # X-Cyl format: "4-Cyl", "6 Cylinder"
        (r'\b(\d)[-\s]*[Cc]yl(?:inder)?s?\b', None),  # Config unknown
    ]

    FUEL_TYPE_PATTERNS = {
        r'\b[Dd]iesel\b': 'Diesel',
        r'\b[Gg]as(?:oline)?\b': 'Gas',
        r'\b[Hh]ybrid\b': 'Hybrid',
        r'\b[Ee]lectric\b': 'Electric',
        r'\b[Ff]lex\s*[Ff]uel\b': 'Flex Fuel',
        r'\bE85\b': 'Flex Fuel',
        r'\b[Cc][Nn][Gg]\b': 'CNG',
        r'\b[Pp]ropane\b': 'Propane',
    }

    ASPIRATION_PATTERNS = {
        r'\b[Tt]urbo(?:charged)?\b': 'Turbo',
        r'\b[Ss]uper\s*[Cc]harged\b': 'Supercharged',
        r'\b[Tt]win\s*[Tt]urbo\b': 'Twin Turbo',
        r'\b[Bb]i[-\s]*[Tt]urbo\b': 'Twin Turbo',
        r'\b[Nn]atural(?:ly)?\s*[Aa]spirated\b': 'Natural',
        r'\bN/?A\b': 'Natural',
    }

    BRAND_NAMES = [
        'EcoBoost', 'EcoTec', 'EcoTec3', 'HEMI', 'Pentastar',
        'Coyote', 'Vortec', 'Duramax', 'Power Stroke', 'Powerstroke',
        'SkyActiv', 'SKYACTIV', 'BlueMotion', 'TSI', 'TFSI',
        'LS', 'LT', 'Triton', 'Modular', 'Magnum', 'VQ',
        'N54', 'N55', 'B58', 'S55', 'M54', 'M52',
    ]

    def __init__(self):
        self.stats = {
            'total_processed': 0,
            'fully_parsed': 0,
            'partially_parsed': 0,
            'unparseable': 0
        }
        self.unparseable_engines: List[str] = []

    def parse(self, engine_str: str) -> EngineInfo:
        """
        Parse an engine description string

        Args:
            engine_str: Raw engine description

        Returns:
            EngineInfo with extracted components
        """
        self.stats['total_processed'] += 1

        if pd.isna(engine_str) or str(engine_str).strip() == '':
            return EngineInfo(raw_input='')

        engine_str = str(engine_str).strip()
        info = EngineInfo(raw_input=engine_str)

        # Extract displacement
        displacement = self._extract_displacement(engine_str)
        if displacement:
            info.displacement = displacement['formatted']
            info.displacement_liters = displacement['liters']
            info.displacement_cc = displacement['cc']

        # Extract cylinder configuration
        config = self._extract_cylinder_config(engine_str)
        if config:
            info.cylinder_count = config['count']
            info.cylinder_config = config['formatted']
            info.block_type = config['block_type']

        # Extract fuel type
        info.fuel_type = self._extract_fuel_type(engine_str)

        # Extract aspiration
        info.aspiration = self._extract_aspiration(engine_str)

        # Extract brand name
        info.brand_name = self._extract_brand_name(engine_str)

        # Calculate confidence
        info.confidence = self._calculate_confidence(info)

        # Track statistics
        if info.displacement and info.cylinder_config:
            self.stats['fully_parsed'] += 1
        elif info.displacement or info.cylinder_config:
            self.stats['partially_parsed'] += 1
        else:
            self.stats['unparseable'] += 1
            if engine_str not in self.unparseable_engines:
                self.unparseable_engines.append(engine_str)

        return info

    def _extract_displacement(self, engine_str: str) -> Optional[Dict]:
        """Extract displacement from engine string"""
        for pattern, unit_type in self.DISPLACEMENT_PATTERNS:
            match = re.search(pattern, engine_str)
            if match:
                value = float(match.group(1))

                if unit_type == 'cc':
                    # Convert CC to liters
                    liters = value / 1000
                    cc = int(value)
                elif unit_type == 'liters':
                    liters = value
                    cc = int(value * 1000)
                else:
                    liters = value
                    cc = int(value * 1000)

                return {
                    'formatted': f"{liters:.1f}L",
                    'liters': round(liters, 1),
                    'cc': cc
                }

        return None

    def _extract_cylinder_config(self, engine_str: str) -> Optional[Dict]:
        """Extract cylinder configuration from engine string"""
        for pattern, block_type in self.CYLINDER_CONFIG_PATTERNS:
            match = re.search(pattern, engine_str)
            if match:
                count = int(match.group(1))

                # Infer block type if not explicit
                if block_type is None:
                    if count <= 4:
                        block_type = 'I'  # Assume inline for 4 or fewer
                    elif count == 6:
                        block_type = 'V'  # Assume V for 6 (most common)
                    else:
                        block_type = 'V'  # Assume V for 8+

                return {
                    'count': count,
                    'block_type': block_type,
                    'formatted': f"{block_type}{count}"
                }

        return None

    def _extract_fuel_type(self, engine_str: str) -> Optional[str]:
        """Extract fuel type from engine string"""
        for pattern, fuel_type in self.FUEL_TYPE_PATTERNS.items():
            if re.search(pattern, engine_str):
                return fuel_type
        return None  # Assume gasoline if not specified

    def _extract_aspiration(self, engine_str: str) -> Optional[str]:
        """Extract aspiration type from engine string"""
        for pattern, aspiration in self.ASPIRATION_PATTERNS.items():
            if re.search(pattern, engine_str):
                return aspiration
        return None  # Assume naturally aspirated if not specified

    def _extract_brand_name(self, engine_str: str) -> Optional[str]:
        """Extract engine brand/marketing name"""
        for brand in self.BRAND_NAMES:
            if re.search(rf'\b{re.escape(brand)}\b', engine_str, re.IGNORECASE):
                return brand
        return None

    def _calculate_confidence(self, info: EngineInfo) -> float:
        """Calculate confidence score for the parse"""
        score = 0.0
        total_weight = 0.0

        # Displacement is most important
        if info.displacement:
            score += 0.4
        total_weight += 0.4

        # Cylinder config is second most important
        if info.cylinder_config:
            score += 0.3
        total_weight += 0.3

        # Other components
        if info.fuel_type:
            score += 0.1
        total_weight += 0.1

        if info.aspiration:
            score += 0.1
        total_weight += 0.1

        if info.brand_name:
            score += 0.1
        total_weight += 0.1

        return score / total_weight if total_weight > 0 else 0.0

    def parse_column(
        self,
        df: pd.DataFrame,
        column: str,
        add_parsed_columns: bool = True
    ) -> Tuple[pd.DataFrame, List[ValidationIssue]]:
        """
        Parse engine column and optionally add parsed component columns

        Args:
            df: DataFrame to process
            column: Column containing engine descriptions
            add_parsed_columns: Whether to add individual component columns

        Returns:
            Tuple of (modified DataFrame, list of issues)
        """
        logger.info(f"Parsing engine descriptions in column '{column}'")

        df = df.copy()
        issues = []

        # Parse each row
        parsed_data = []
        for idx, row in df.iterrows():
            engine_str = row[column]
            info = self.parse(engine_str)
            parsed_data.append(info)

            if info.confidence < 0.5 and engine_str:
                issues.append(ValidationIssue(
                    row_number=idx + 2,
                    part_number=str(row.get('Part Number', 'UNKNOWN')),
                    issue_type=IssueType.UNPARSEABLE_ENGINE,
                    severity=Severity.MEDIUM,
                    field=column,
                    description=f"Low confidence engine parse: '{engine_str}'",
                    original_value=str(engine_str),
                    suggested_fix=info.to_vcdb_format() if info.displacement else None,
                    auto_fixable=False
                ))

        # Add parsed columns if requested
        if add_parsed_columns:
            df['Engine_Displacement'] = [p.displacement for p in parsed_data]
            df['Engine_Liters'] = [p.displacement_liters for p in parsed_data]
            df['Engine_Cylinders'] = [p.cylinder_count for p in parsed_data]
            df['Engine_Config'] = [p.cylinder_config for p in parsed_data]
            df['Engine_Fuel'] = [p.fuel_type for p in parsed_data]
            df['Engine_Aspiration'] = [p.aspiration for p in parsed_data]
            df['Engine_Brand'] = [p.brand_name for p in parsed_data]
            df['Engine_Standardized'] = [p.to_vcdb_format() for p in parsed_data]

        logger.info(f"Engine parsing complete:")
        logger.info(f"  Fully parsed: {self.stats['fully_parsed']}")
        logger.info(f"  Partially parsed: {self.stats['partially_parsed']}")
        logger.info(f"  Unparseable: {self.stats['unparseable']}")

        return df, issues

    def get_unparseable(self) -> List[str]:
        """Get list of engine strings that couldn't be parsed"""
        return self.unparseable_engines.copy()

    def get_stats(self) -> Dict:
        """Get parsing statistics"""
        return self.stats.copy()
