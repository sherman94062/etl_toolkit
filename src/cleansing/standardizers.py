"""
Data Standardizers
==================

Standardize vehicle make and model names to VCdb-compliant values.
"""

import pandas as pd
from typing import Dict, List, Tuple, Optional, Set
import re
from pathlib import Path
import json

from ..utils.logging_config import get_logger
from ..utils.models import ValidationIssue, Severity, IssueType

logger = get_logger(__name__)


class MakeStandardizer:
    """
    Standardize vehicle make names to VCdb format

    Handles common variations, misspellings, and abbreviations.
    Learns from manual corrections for continuous improvement.
    """

    # Standard VCdb makes with common variations
    # In production, this would be loaded from VCdb database
    STANDARD_MAKES: Dict[str, List[str]] = {
        'ACURA': ['acura'],
        'ALFA ROMEO': ['alfa romeo', 'alfa', 'alfaromeo'],
        'ASTON MARTIN': ['aston martin', 'aston', 'astonmartin'],
        'AUDI': ['audi'],
        'BENTLEY': ['bentley'],
        'BMW': ['bmw', 'b.m.w.', 'bayerische'],
        'BUICK': ['buick'],
        'CADILLAC': ['cadillac', 'caddy', 'cadi'],
        'CHEVROLET': ['chevrolet', 'chevy', 'chev', 'chevrolete', 'chevolet'],
        'CHRYSLER': ['chrysler', 'chrylser'],
        'DODGE': ['dodge'],
        'FERRARI': ['ferrari'],
        'FIAT': ['fiat'],
        'FORD': ['ford', 'ford motor', 'ford motor company'],
        'GENESIS': ['genesis'],
        'GMC': ['gmc', 'g.m.c.', 'general motors'],
        'HONDA': ['honda', 'honda motor'],
        'HYUNDAI': ['hyundai', 'hundai', 'hyndai'],
        'INFINITI': ['infiniti', 'infinity'],
        'JAGUAR': ['jaguar', 'jag'],
        'JEEP': ['jeep'],
        'KIA': ['kia'],
        'LAMBORGHINI': ['lamborghini', 'lambo'],
        'LAND ROVER': ['land rover', 'landrover', 'range rover'],
        'LEXUS': ['lexus'],
        'LINCOLN': ['lincoln'],
        'LOTUS': ['lotus'],
        'MASERATI': ['maserati'],
        'MAZDA': ['mazda'],
        'MCLAREN': ['mclaren', 'mc laren'],
        'MERCEDES-BENZ': ['mercedes-benz', 'mercedes benz', 'mercedes', 'merc', 'mb', 'benz'],
        'MERCURY': ['mercury'],
        'MINI': ['mini', 'mini cooper'],
        'MITSUBISHI': ['mitsubishi', 'mitsibushi', 'mitsu'],
        'NISSAN': ['nissan', 'datsun'],
        'OLDSMOBILE': ['oldsmobile', 'olds'],
        'PLYMOUTH': ['plymouth'],
        'PONTIAC': ['pontiac'],
        'PORSCHE': ['porsche'],
        'RAM': ['ram', 'ram trucks', 'dodge ram'],
        'ROLLS-ROYCE': ['rolls-royce', 'rolls royce', 'rollsroyce', 'rr'],
        'SAAB': ['saab'],
        'SATURN': ['saturn'],
        'SCION': ['scion'],
        'SUBARU': ['subaru'],
        'SUZUKI': ['suzuki'],
        'TESLA': ['tesla'],
        'TOYOTA': ['toyota', 'toyota motor'],
        'VOLKSWAGEN': ['volkswagen', 'vw', 'v.w.', 'volks'],
        'VOLVO': ['volvo'],
    }

    def __init__(self, custom_mappings: Optional[Dict[str, str]] = None):
        """
        Initialize the make standardizer

        Args:
            custom_mappings: Additional custom mappings {variant: standard}
        """
        # Build reverse lookup
        self.lookup: Dict[str, str] = {}
        for standard, variants in self.STANDARD_MAKES.items():
            self.lookup[standard.lower()] = standard
            for variant in variants:
                self.lookup[variant.lower().strip()] = standard

        # Add custom mappings
        if custom_mappings:
            for variant, standard in custom_mappings.items():
                self.lookup[variant.lower().strip()] = standard.upper()

        # Track unknown makes for learning
        self.unknown_makes: Set[str] = set()

        # Track standardization statistics
        self.stats = {
            'total_processed': 0,
            'already_standard': 0,
            'standardized': 0,
            'unknown': 0
        }

    def standardize(self, make: str) -> Tuple[str, bool, Optional[str]]:
        """
        Standardize a make name

        Args:
            make: Original make name

        Returns:
            Tuple of (standardized_make, was_changed, original_value)
        """
        self.stats['total_processed'] += 1

        if pd.isna(make) or str(make).strip() == '':
            return None, False, None

        original = str(make).strip()
        clean_make = original.lower()

        # Direct lookup
        if clean_make in self.lookup:
            standard = self.lookup[clean_make]
            was_changed = (standard != original.upper())
            if was_changed:
                self.stats['standardized'] += 1
            else:
                self.stats['already_standard'] += 1
            return standard, was_changed, original if was_changed else None

        # Try fuzzy matching for common typos
        standard = self._fuzzy_match(clean_make)
        if standard:
            self.stats['standardized'] += 1
            return standard, True, original

        # Unknown make - track for review
        self.unknown_makes.add(original)
        self.stats['unknown'] += 1
        logger.warning(f"Unknown make: '{original}' - needs manual review")
        return original.upper(), False, None

    def _fuzzy_match(self, make: str) -> Optional[str]:
        """
        Try to match using fuzzy logic for common typos

        Returns standard make name or None
        """
        # Remove common noise
        cleaned = re.sub(r'[^\w\s]', '', make)  # Remove punctuation
        cleaned = re.sub(r'\s+', ' ', cleaned).strip()

        # Check cleaned version
        if cleaned in self.lookup:
            return self.lookup[cleaned]

        # Check if it starts with a known make
        for variant, standard in self.lookup.items():
            if cleaned.startswith(variant) or variant.startswith(cleaned):
                if len(cleaned) >= 3 and len(variant) >= 3:  # Avoid false positives
                    return standard

        return None

    def standardize_column(self, df: pd.DataFrame, column: str) -> Tuple[pd.DataFrame, List[ValidationIssue]]:
        """
        Standardize an entire column of make names

        Args:
            df: DataFrame to process
            column: Column name containing make names

        Returns:
            Tuple of (modified DataFrame, list of issues)
        """
        issues = []
        df = df.copy()

        # Track changes for logging
        changes = []

        for idx, row in df.iterrows():
            original = row[column]
            standard, was_changed, orig_val = self.standardize(original)

            if was_changed:
                df.at[idx, column] = standard
                changes.append((idx, orig_val, standard))

                # Create issue for tracking
                issues.append(ValidationIssue(
                    row_number=idx + 2,
                    part_number=str(row.get('Part Number', row.get(df.columns[0], 'UNKNOWN'))),
                    issue_type=IssueType.NON_STANDARD_MAKE,
                    severity=Severity.LOW,
                    field=column,
                    description=f"Standardized make name",
                    original_value=orig_val,
                    suggested_fix=standard,
                    auto_fixable=True,
                    fixed=True
                ))

            elif standard is None:
                df.at[idx, column] = None

        logger.info(f"Make standardization: {len(changes)} values changed")

        return df, issues

    def get_unknown_makes(self) -> List[str]:
        """Get list of makes that couldn't be standardized"""
        return sorted(list(self.unknown_makes))

    def add_mapping(self, variant: str, standard: str):
        """Add a new mapping (for learning from manual corrections)"""
        self.lookup[variant.lower().strip()] = standard.upper()
        self.unknown_makes.discard(variant)

    def save_mappings(self, file_path: str):
        """Save current mappings to JSON file"""
        with open(file_path, 'w') as f:
            json.dump(self.lookup, f, indent=2)
        logger.info(f"Saved {len(self.lookup)} mappings to {file_path}")

    def load_mappings(self, file_path: str):
        """Load additional mappings from JSON file"""
        with open(file_path, 'r') as f:
            custom = json.load(f)
        for variant, standard in custom.items():
            self.lookup[variant.lower().strip()] = standard.upper()
        logger.info(f"Loaded {len(custom)} mappings from {file_path}")

    def get_stats(self) -> Dict:
        """Get standardization statistics"""
        return self.stats.copy()


class ModelStandardizer:
    """
    Standardize vehicle model names

    Handles common variations and formatting inconsistencies.
    """

    # Model name patterns to standardize
    MODEL_PATTERNS = [
        # Remove year ranges from model names
        (r'\s*\d{2,4}\s*-\s*\d{2,4}\s*', ' '),
        # Standardize common suffixes
        (r'\bpick\s*up\b', 'Pickup', re.IGNORECASE),
        (r'\bsuv\b', 'SUV', re.IGNORECASE),
        (r'\bext\.?\s*cab\b', 'Extended Cab', re.IGNORECASE),
        (r'\bcrew\s*cab\b', 'Crew Cab', re.IGNORECASE),
        (r'\breg\.?\s*cab\b', 'Regular Cab', re.IGNORECASE),
        (r'\b4dr\b', '4-Door', re.IGNORECASE),
        (r'\b2dr\b', '2-Door', re.IGNORECASE),
        (r'\b4wd\b', '4WD', re.IGNORECASE),
        (r'\bawd\b', 'AWD', re.IGNORECASE),
        (r'\b2wd\b', '2WD', re.IGNORECASE),
    ]

    # Known model standardizations
    MODEL_MAPPINGS = {
        # Chevrolet
        'silverado 1500': 'Silverado 1500',
        'silverado 2500hd': 'Silverado 2500 HD',
        'silverado 2500 hd': 'Silverado 2500 HD',
        'silverado 3500hd': 'Silverado 3500 HD',
        'silverado 3500 hd': 'Silverado 3500 HD',
        'colorado': 'Colorado',
        'camaro': 'Camaro',
        'corvette': 'Corvette',
        'tahoe': 'Tahoe',
        'suburban': 'Suburban',
        'equinox': 'Equinox',
        'traverse': 'Traverse',
        'malibu': 'Malibu',

        # Ford
        'f-150': 'F-150',
        'f150': 'F-150',
        'f 150': 'F-150',
        'f-250': 'F-250',
        'f250': 'F-250',
        'f-350': 'F-350',
        'f350': 'F-350',
        'mustang': 'Mustang',
        'explorer': 'Explorer',
        'escape': 'Escape',
        'expedition': 'Expedition',
        'ranger': 'Ranger',
        'bronco': 'Bronco',

        # Toyota
        'camry': 'Camry',
        'corolla': 'Corolla',
        'rav4': 'RAV4',
        'rav 4': 'RAV4',
        'tacoma': 'Tacoma',
        'tundra': 'Tundra',
        'highlander': 'Highlander',
        '4runner': '4Runner',
        '4 runner': '4Runner',
        'prius': 'Prius',

        # Honda
        'accord': 'Accord',
        'civic': 'Civic',
        'cr-v': 'CR-V',
        'crv': 'CR-V',
        'pilot': 'Pilot',
        'odyssey': 'Odyssey',
        'ridgeline': 'Ridgeline',

        # Jeep
        'wrangler': 'Wrangler',
        'cherokee': 'Cherokee',
        'grand cherokee': 'Grand Cherokee',
        'compass': 'Compass',
        'renegade': 'Renegade',
        'gladiator': 'Gladiator',

        # RAM
        '1500': '1500',
        '2500': '2500',
        '3500': '3500',
        'promaster': 'ProMaster',
    }

    def __init__(self):
        self.unknown_models: Set[str] = set()
        self.stats = {
            'total_processed': 0,
            'standardized': 0,
            'unknown': 0
        }

    def standardize(self, model: str, make: Optional[str] = None) -> Tuple[str, bool]:
        """
        Standardize a model name

        Args:
            model: Original model name
            make: Optional make name for context

        Returns:
            Tuple of (standardized_model, was_changed)
        """
        self.stats['total_processed'] += 1

        if pd.isna(model) or str(model).strip() == '':
            return None, False

        original = str(model).strip()
        cleaned = original

        # Apply pattern replacements
        for pattern, replacement, *flags in self.MODEL_PATTERNS:
            flag = flags[0] if flags else 0
            cleaned = re.sub(pattern, replacement, cleaned, flags=flag)

        # Normalize whitespace
        cleaned = re.sub(r'\s+', ' ', cleaned).strip()

        # Check known mappings
        lookup_key = cleaned.lower()
        if lookup_key in self.MODEL_MAPPINGS:
            standardized = self.MODEL_MAPPINGS[lookup_key]
            self.stats['standardized'] += 1
            return standardized, (standardized != original)

        # Title case if not found
        if cleaned != original:
            self.stats['standardized'] += 1
            return cleaned, True

        self.unknown_models.add(original)
        return original, False

    def standardize_column(self, df: pd.DataFrame, column: str) -> pd.DataFrame:
        """Standardize an entire column of model names"""
        df = df.copy()

        for idx, row in df.iterrows():
            make = row.get('Make') if 'Make' in df.columns else None
            standard, was_changed = self.standardize(row[column], make)
            if was_changed:
                df.at[idx, column] = standard

        return df
