"""
VCdb Mapper
===========

Map vehicle information to VCdb BaseVehicle IDs.

In production, this would connect to actual VCdb database.
For this toolkit, we use a comprehensive lookup table and fuzzy matching.
"""

import pandas as pd
from typing import Dict, List, Optional, Tuple, Any
from dataclasses import dataclass, field
import re
import json
from pathlib import Path

from ..utils.logging_config import get_logger
from ..utils.models import MappingResult, ValidationIssue, Severity, IssueType

logger = get_logger(__name__)


@dataclass
class VehicleKey:
    """Key for vehicle lookup"""
    year: int
    make: str
    model: str
    submodel: Optional[str] = None
    engine: Optional[str] = None

    def to_tuple(self) -> Tuple:
        return (self.year, self.make.upper(), self.model.upper())

    def to_full_tuple(self) -> Tuple:
        return (
            self.year,
            self.make.upper(),
            self.model.upper(),
            self.submodel.upper() if self.submodel else None,
            self.engine.upper() if self.engine else None
        )


@dataclass
class BaseVehicle:
    """Represents a VCdb BaseVehicle record"""
    basevehicle_id: int
    year: int
    make_id: int
    make_name: str
    model_id: int
    model_name: str
    submodel_id: Optional[int] = None
    submodel_name: Optional[str] = None

    def display_name(self) -> str:
        parts = [str(self.year), self.make_name, self.model_name]
        if self.submodel_name:
            parts.append(self.submodel_name)
        return ' '.join(parts)


class VCdbMapper:
    """
    Map vehicle information to VCdb BaseVehicle IDs

    Features:
    - Exact matching on Year/Make/Model
    - Fuzzy matching for model name variations
    - Handles submodel disambiguation
    - Tracks mapping decisions for audit
    - Learns from manual corrections
    """

    def __init__(self, vcdb_data: Optional[Dict] = None, vcdb_file: Optional[str] = None):
        """
        Initialize the VCdb mapper

        Args:
            vcdb_data: Dictionary of VCdb reference data
            vcdb_file: Path to VCdb reference JSON file
        """
        # Primary lookup: (year, make, model) -> list of BaseVehicle options
        self.lookup: Dict[Tuple, List[BaseVehicle]] = {}

        # Secondary lookup: (year, make, model, submodel) -> BaseVehicle
        self.submodel_lookup: Dict[Tuple, BaseVehicle] = {}

        # Make name lookup for ID
        self.make_lookup: Dict[str, int] = {}

        # Model name lookup
        self.model_lookup: Dict[Tuple[int, str], int] = {}  # (make_id, model_name) -> model_id

        # Load reference data
        if vcdb_data:
            self._load_from_dict(vcdb_data)
        elif vcdb_file:
            self._load_from_file(vcdb_file)
        else:
            # Load built-in sample data
            self._load_sample_data()

        # Statistics
        self.stats = {
            'total_lookups': 0,
            'exact_matches': 0,
            'fuzzy_matches': 0,
            'multiple_matches': 0,
            'no_matches': 0
        }

        # Track unmatched for review
        self.unmatched: List[VehicleKey] = []

        # Manual mapping overrides (learned from user corrections)
        self.manual_mappings: Dict[Tuple, int] = {}

    def _load_from_dict(self, data: Dict):
        """Load VCdb data from dictionary"""
        for item in data.get('base_vehicles', []):
            bv = BaseVehicle(
                basevehicle_id=item['id'],
                year=item['year'],
                make_id=item['make_id'],
                make_name=item['make'],
                model_id=item['model_id'],
                model_name=item['model'],
                submodel_id=item.get('submodel_id'),
                submodel_name=item.get('submodel')
            )

            # Add to lookups
            key = (bv.year, bv.make_name.upper(), bv.model_name.upper())
            if key not in self.lookup:
                self.lookup[key] = []
            self.lookup[key].append(bv)

            if bv.submodel_name:
                subkey = key + (bv.submodel_name.upper(),)
                self.submodel_lookup[subkey] = bv

            # Track makes and models
            self.make_lookup[bv.make_name.upper()] = bv.make_id
            self.model_lookup[(bv.make_id, bv.model_name.upper())] = bv.model_id

        logger.info(f"Loaded {len(self.lookup)} unique Year/Make/Model combinations")

    def _load_from_file(self, file_path: str):
        """Load VCdb data from JSON file"""
        with open(file_path, 'r') as f:
            data = json.load(f)
        self._load_from_dict(data)

    def _load_sample_data(self):
        """Load built-in sample data for demonstration"""
        # Sample VCdb data covering common vehicles
        sample_data = {'base_vehicles': []}
        basevid = 100000

        # Generate sample data for common vehicles
        common_vehicles = [
            # Chevrolet
            ('CHEVROLET', 'Silverado 1500', range(2000, 2025)),
            ('CHEVROLET', 'Silverado 2500 HD', range(2000, 2025)),
            ('CHEVROLET', 'Colorado', range(2004, 2025)),
            ('CHEVROLET', 'Tahoe', range(1995, 2025)),
            ('CHEVROLET', 'Suburban', range(1992, 2025)),
            ('CHEVROLET', 'Equinox', range(2005, 2025)),
            ('CHEVROLET', 'Camaro', range(1967, 2025)),
            ('CHEVROLET', 'Corvette', range(1953, 2025)),
            ('CHEVROLET', 'Malibu', range(1997, 2025)),

            # Ford
            ('FORD', 'F-150', range(1975, 2025)),
            ('FORD', 'F-250 Super Duty', range(1999, 2025)),
            ('FORD', 'F-350 Super Duty', range(1999, 2025)),
            ('FORD', 'Mustang', range(1964, 2025)),
            ('FORD', 'Explorer', range(1991, 2025)),
            ('FORD', 'Escape', range(2001, 2025)),
            ('FORD', 'Ranger', range(1983, 2025)),
            ('FORD', 'Bronco', range(1966, 1996)),
            ('FORD', 'Bronco', range(2021, 2025)),

            # Toyota
            ('TOYOTA', 'Camry', range(1983, 2025)),
            ('TOYOTA', 'Corolla', range(1968, 2025)),
            ('TOYOTA', 'RAV4', range(1996, 2025)),
            ('TOYOTA', 'Tacoma', range(1995, 2025)),
            ('TOYOTA', 'Tundra', range(2000, 2025)),
            ('TOYOTA', 'Highlander', range(2001, 2025)),
            ('TOYOTA', '4Runner', range(1984, 2025)),

            # Honda
            ('HONDA', 'Accord', range(1976, 2025)),
            ('HONDA', 'Civic', range(1973, 2025)),
            ('HONDA', 'CR-V', range(1997, 2025)),
            ('HONDA', 'Pilot', range(2003, 2025)),
            ('HONDA', 'Odyssey', range(1995, 2025)),

            # RAM
            ('RAM', '1500', range(2011, 2025)),
            ('RAM', '2500', range(2011, 2025)),
            ('RAM', '3500', range(2011, 2025)),

            # Jeep
            ('JEEP', 'Wrangler', range(1987, 2025)),
            ('JEEP', 'Grand Cherokee', range(1993, 2025)),
            ('JEEP', 'Cherokee', range(1984, 2025)),
            ('JEEP', 'Gladiator', range(2020, 2025)),

            # GMC
            ('GMC', 'Sierra 1500', range(1999, 2025)),
            ('GMC', 'Sierra 2500 HD', range(2001, 2025)),
            ('GMC', 'Canyon', range(2004, 2025)),
            ('GMC', 'Yukon', range(1992, 2025)),

            # Nissan
            ('NISSAN', 'Altima', range(1993, 2025)),
            ('NISSAN', 'Sentra', range(1982, 2025)),
            ('NISSAN', 'Rogue', range(2008, 2025)),
            ('NISSAN', 'Titan', range(2004, 2025)),
            ('NISSAN', 'Frontier', range(1998, 2025)),

            # Hyundai
            ('HYUNDAI', 'Elantra', range(1992, 2025)),
            ('HYUNDAI', 'Sonata', range(1989, 2025)),
            ('HYUNDAI', 'Tucson', range(2005, 2025)),
            ('HYUNDAI', 'Santa Fe', range(2001, 2025)),

            # Kia
            ('KIA', 'Optima', range(2001, 2020)),
            ('KIA', 'K5', range(2021, 2025)),
            ('KIA', 'Sorento', range(2003, 2025)),
            ('KIA', 'Sportage', range(1995, 2025)),
        ]

        make_ids = {}
        model_ids = {}

        for make, model, years in common_vehicles:
            if make not in make_ids:
                make_ids[make] = len(make_ids) + 1

            model_key = (make, model)
            if model_key not in model_ids:
                model_ids[model_key] = len(model_ids) + 1

            for year in years:
                sample_data['base_vehicles'].append({
                    'id': basevid,
                    'year': year,
                    'make_id': make_ids[make],
                    'make': make,
                    'model_id': model_ids[model_key],
                    'model': model
                })
                basevid += 1

        self._load_from_dict(sample_data)

    def lookup_vehicle(
        self,
        year: int,
        make: str,
        model: str,
        submodel: Optional[str] = None,
        engine: Optional[str] = None
    ) -> MappingResult:
        """
        Look up a vehicle and return mapping result

        Args:
            year: Vehicle year
            make: Make name
            model: Model name
            submodel: Optional submodel
            engine: Optional engine (for future use)

        Returns:
            MappingResult with mapping details
        """
        self.stats['total_lookups'] += 1

        vehicle_key = VehicleKey(year, make, model, submodel, engine)

        # Check manual overrides first
        if vehicle_key.to_tuple() in self.manual_mappings:
            basevid = self.manual_mappings[vehicle_key.to_tuple()]
            return MappingResult(
                original_value=f"{year} {make} {model}",
                mapped_id=str(basevid),
                confidence=1.0,
                match_type='manual_override'
            )

        # Try exact match
        key = (year, make.upper(), model.upper())

        if key in self.lookup:
            matches = self.lookup[key]

            if len(matches) == 1:
                # Single match - perfect
                bv = matches[0]
                self.stats['exact_matches'] += 1
                return MappingResult(
                    original_value=f"{year} {make} {model}",
                    mapped_id=str(bv.basevehicle_id),
                    mapped_name=bv.display_name(),
                    confidence=1.0,
                    match_type='exact'
                )
            else:
                # Multiple matches - try submodel disambiguation
                if submodel:
                    subkey = key + (submodel.upper(),)
                    if subkey in self.submodel_lookup:
                        bv = self.submodel_lookup[subkey]
                        self.stats['exact_matches'] += 1
                        return MappingResult(
                            original_value=f"{year} {make} {model} {submodel}",
                            mapped_id=str(bv.basevehicle_id),
                            mapped_name=bv.display_name(),
                            confidence=1.0,
                            match_type='exact_with_submodel'
                        )

                # Return first match but flag for review
                self.stats['multiple_matches'] += 1
                return MappingResult(
                    original_value=f"{year} {make} {model}",
                    mapped_id=str(matches[0].basevehicle_id),
                    mapped_name=matches[0].display_name(),
                    confidence=0.7,
                    match_type='multiple_options',
                    alternatives=[
                        {'id': m.basevehicle_id, 'name': m.display_name()}
                        for m in matches[1:5]  # Show up to 4 alternatives
                    ],
                    needs_review=True
                )

        # Try fuzzy match
        fuzzy_result = self._fuzzy_match(year, make, model)
        if fuzzy_result:
            self.stats['fuzzy_matches'] += 1
            return fuzzy_result

        # No match found
        self.stats['no_matches'] += 1
        self.unmatched.append(vehicle_key)
        return MappingResult(
            original_value=f"{year} {make} {model}",
            confidence=0.0,
            match_type='none',
            needs_review=True
        )

    def _fuzzy_match(
        self,
        year: int,
        make: str,
        model: str
    ) -> Optional[MappingResult]:
        """Try fuzzy matching for model name variations"""
        make_upper = make.upper()
        model_upper = model.upper()

        # Common model name variations to try
        model_variations = [
            model_upper,
            model_upper.replace('-', ' '),
            model_upper.replace(' ', '-'),
            model_upper.replace(' ', ''),
            re.sub(r'\s+', ' ', model_upper),
        ]

        # Try adding common suffixes/prefixes
        if 'HD' not in model_upper:
            model_variations.append(model_upper + ' HD')
        if 'SUPER DUTY' not in model_upper:
            model_variations.append(model_upper + ' SUPER DUTY')

        for model_var in model_variations:
            key = (year, make_upper, model_var)
            if key in self.lookup and key != (year, make_upper, model_upper):
                matches = self.lookup[key]
                bv = matches[0]
                return MappingResult(
                    original_value=f"{year} {make} {model}",
                    mapped_id=str(bv.basevehicle_id),
                    mapped_name=bv.display_name(),
                    confidence=0.8,
                    match_type='fuzzy',
                    needs_review=True
                )

        # Try partial match (model starts with or contains search term)
        for key, matches in self.lookup.items():
            if key[0] == year and key[1] == make_upper:
                if model_upper in key[2] or key[2] in model_upper:
                    bv = matches[0]
                    return MappingResult(
                        original_value=f"{year} {make} {model}",
                        mapped_id=str(bv.basevehicle_id),
                        mapped_name=bv.display_name(),
                        confidence=0.6,
                        match_type='partial',
                        needs_review=True
                    )

        return None

    def map_dataframe(
        self,
        df: pd.DataFrame,
        year_col: str,
        make_col: str,
        model_col: str,
        submodel_col: Optional[str] = None
    ) -> Tuple[pd.DataFrame, List[ValidationIssue]]:
        """
        Map all vehicles in a DataFrame to VCdb IDs

        Args:
            df: DataFrame with vehicle data
            year_col: Column name for year
            make_col: Column name for make
            model_col: Column name for model
            submodel_col: Optional column name for submodel

        Returns:
            Tuple of (DataFrame with BaseVehicleID, list of issues)
        """
        logger.info(f"Mapping {len(df)} vehicles to VCdb")

        df = df.copy()
        issues = []

        # Add columns for mapping results
        df['BaseVehicleID'] = None
        df['VCdb_Match_Type'] = None
        df['VCdb_Confidence'] = None
        df['VCdb_NeedsReview'] = False

        for idx, row in df.iterrows():
            year = row[year_col]
            make = row[make_col]
            model = row[model_col]
            submodel = row[submodel_col] if submodel_col else None

            # Skip if missing required data
            if pd.isna(year) or pd.isna(make) or pd.isna(model):
                continue

            try:
                year = int(year)
            except (ValueError, TypeError):
                continue

            result = self.lookup_vehicle(year, str(make), str(model), submodel)

            df.at[idx, 'BaseVehicleID'] = result.mapped_id
            df.at[idx, 'VCdb_Match_Type'] = result.match_type
            df.at[idx, 'VCdb_Confidence'] = result.confidence
            df.at[idx, 'VCdb_NeedsReview'] = result.needs_review

            if result.match_type == 'none':
                issues.append(ValidationIssue(
                    row_number=idx + 2,
                    part_number=str(row.get('Part Number', 'UNKNOWN')),
                    issue_type=IssueType.NO_VCDB_MATCH,
                    severity=Severity.HIGH,
                    field='Year/Make/Model',
                    description=f"No VCdb match for: {year} {make} {model}",
                    original_value=f"{year} {make} {model}",
                    auto_fixable=False
                ))
            elif result.needs_review:
                issues.append(ValidationIssue(
                    row_number=idx + 2,
                    part_number=str(row.get('Part Number', 'UNKNOWN')),
                    issue_type=IssueType.MULTIPLE_VCDB_MATCHES,
                    severity=Severity.MEDIUM,
                    field='Year/Make/Model',
                    description=f"VCdb match needs review: {result.match_type}",
                    original_value=f"{year} {make} {model}",
                    suggested_fix=result.mapped_name,
                    auto_fixable=False
                ))

        # Log statistics
        logger.info(f"VCdb mapping complete:")
        logger.info(f"  Exact matches: {self.stats['exact_matches']}")
        logger.info(f"  Fuzzy matches: {self.stats['fuzzy_matches']}")
        logger.info(f"  Multiple options: {self.stats['multiple_matches']}")
        logger.info(f"  No matches: {self.stats['no_matches']}")

        return df, issues

    def add_manual_mapping(self, year: int, make: str, model: str, basevehicle_id: int):
        """Add a manual mapping override"""
        key = (year, make.upper(), model.upper())
        self.manual_mappings[key] = basevehicle_id
        logger.info(f"Added manual mapping: {year} {make} {model} -> {basevehicle_id}")

    def get_unmatched(self) -> List[Dict]:
        """Get list of unmatched vehicles"""
        return [
            {'year': v.year, 'make': v.make, 'model': v.model}
            for v in self.unmatched
        ]

    def get_stats(self) -> Dict:
        """Get mapping statistics"""
        return self.stats.copy()

    def save_manual_mappings(self, file_path: str):
        """Save manual mappings to file"""
        mappings = {
            f"{k[0]}|{k[1]}|{k[2]}": v
            for k, v in self.manual_mappings.items()
        }
        with open(file_path, 'w') as f:
            json.dump(mappings, f, indent=2)

    def load_manual_mappings(self, file_path: str):
        """Load manual mappings from file"""
        with open(file_path, 'r') as f:
            mappings = json.load(f)
        for key_str, basevid in mappings.items():
            parts = key_str.split('|')
            key = (int(parts[0]), parts[1], parts[2])
            self.manual_mappings[key] = basevid
