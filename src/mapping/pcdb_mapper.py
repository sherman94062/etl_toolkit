"""
PCdb Mapper
===========

Map part descriptions to PCdb Part Type IDs.

In production, this would connect to actual PCdb database.
"""

import pandas as pd
from typing import Dict, List, Optional, Tuple
import re
import json

from ..utils.logging_config import get_logger
from ..utils.models import MappingResult, ValidationIssue, Severity, IssueType

logger = get_logger(__name__)


class PCdbMapper:
    """
    Map part descriptions to PCdb Part Type IDs

    Features:
    - Keyword-based matching
    - Synonym handling
    - Category hierarchy support
    - Learning from manual corrections
    """

    # Sample PCdb part types with keywords
    # Format: part_type_id: (name, [keywords], category)
    PART_TYPES = {
        # Brakes
        5340: ('Brake Pad Set', ['brake pad', 'brake pads', 'disc pad', 'pad set'], 'Brakes'),
        5342: ('Brake Rotor', ['brake rotor', 'disc rotor', 'rotor'], 'Brakes'),
        5344: ('Brake Caliper', ['brake caliper', 'caliper'], 'Brakes'),
        5346: ('Brake Drum', ['brake drum', 'drum'], 'Brakes'),
        5348: ('Brake Shoe Set', ['brake shoe', 'brake shoes', 'shoe set'], 'Brakes'),
        5350: ('Brake Master Cylinder', ['master cylinder', 'brake master'], 'Brakes'),
        5352: ('Brake Hose', ['brake hose', 'brake line'], 'Brakes'),
        5354: ('Brake Hardware Kit', ['brake hardware', 'hardware kit'], 'Brakes'),

        # Engine
        5400: ('Oil Filter', ['oil filter'], 'Engine'),
        5402: ('Air Filter', ['air filter', 'air cleaner'], 'Engine'),
        5404: ('Fuel Filter', ['fuel filter'], 'Engine'),
        5406: ('Spark Plug', ['spark plug', 'spark plugs'], 'Engine'),
        5408: ('Ignition Coil', ['ignition coil', 'coil pack'], 'Engine'),
        5410: ('Water Pump', ['water pump', 'coolant pump'], 'Engine'),
        5412: ('Thermostat', ['thermostat'], 'Engine'),
        5414: ('Timing Belt', ['timing belt'], 'Engine'),
        5416: ('Timing Chain', ['timing chain'], 'Engine'),
        5418: ('Serpentine Belt', ['serpentine belt', 'drive belt', 'accessory belt'], 'Engine'),
        5420: ('Alternator', ['alternator'], 'Engine'),
        5422: ('Starter Motor', ['starter motor', 'starter'], 'Engine'),
        5424: ('Radiator', ['radiator'], 'Engine'),
        5426: ('Radiator Hose', ['radiator hose', 'coolant hose'], 'Engine'),
        5428: ('Fuel Pump', ['fuel pump'], 'Engine'),
        5430: ('Oxygen Sensor', ['oxygen sensor', 'o2 sensor', 'lambda sensor'], 'Engine'),
        5432: ('Mass Air Flow Sensor', ['mass air flow', 'maf sensor', 'maf'], 'Engine'),
        5434: ('Throttle Body', ['throttle body'], 'Engine'),
        5436: ('EGR Valve', ['egr valve', 'egr'], 'Engine'),
        5438: ('PCV Valve', ['pcv valve', 'pcv'], 'Engine'),
        5440: ('Engine Mount', ['engine mount', 'motor mount'], 'Engine'),
        5442: ('Valve Cover Gasket', ['valve cover gasket', 'rocker cover gasket'], 'Engine'),
        5444: ('Head Gasket', ['head gasket', 'cylinder head gasket'], 'Engine'),
        5446: ('Intake Manifold Gasket', ['intake manifold gasket', 'intake gasket'], 'Engine'),
        5448: ('Oil Pan Gasket', ['oil pan gasket'], 'Engine'),

        # Suspension & Steering
        5500: ('Control Arm', ['control arm', 'a-arm', 'wishbone'], 'Suspension'),
        5502: ('Ball Joint', ['ball joint'], 'Suspension'),
        5504: ('Tie Rod End', ['tie rod end', 'tie rod'], 'Suspension'),
        5506: ('Sway Bar Link', ['sway bar link', 'stabilizer link'], 'Suspension'),
        5508: ('Shock Absorber', ['shock absorber', 'shock', 'strut'], 'Suspension'),
        5510: ('Strut Assembly', ['strut assembly', 'complete strut'], 'Suspension'),
        5512: ('Coil Spring', ['coil spring', 'suspension spring'], 'Suspension'),
        5514: ('Leaf Spring', ['leaf spring'], 'Suspension'),
        5516: ('Wheel Hub Assembly', ['wheel hub', 'hub assembly', 'hub bearing'], 'Suspension'),
        5518: ('Wheel Bearing', ['wheel bearing', 'front bearing', 'rear bearing'], 'Suspension'),
        5520: ('CV Axle', ['cv axle', 'cv shaft', 'half shaft', 'drive axle'], 'Suspension'),
        5522: ('CV Joint', ['cv joint', 'cv boot'], 'Suspension'),
        5524: ('Power Steering Pump', ['power steering pump', 'ps pump'], 'Suspension'),
        5526: ('Power Steering Hose', ['power steering hose', 'ps hose'], 'Suspension'),
        5528: ('Rack and Pinion', ['rack and pinion', 'steering rack'], 'Suspension'),

        # Electrical
        5600: ('Battery', ['battery', 'car battery'], 'Electrical'),
        5602: ('Headlight Bulb', ['headlight bulb', 'headlamp bulb'], 'Electrical'),
        5604: ('Tail Light Bulb', ['tail light bulb', 'taillight bulb'], 'Electrical'),
        5606: ('Turn Signal Bulb', ['turn signal bulb', 'blinker bulb'], 'Electrical'),
        5608: ('Fuse', ['fuse', 'blade fuse'], 'Electrical'),
        5610: ('Relay', ['relay'], 'Electrical'),
        5612: ('Window Regulator', ['window regulator', 'window motor'], 'Electrical'),
        5614: ('Door Lock Actuator', ['door lock actuator', 'lock actuator'], 'Electrical'),
        5616: ('Blower Motor', ['blower motor', 'heater motor'], 'Electrical'),
        5618: ('Wiper Motor', ['wiper motor', 'windshield wiper motor'], 'Electrical'),
        5620: ('Wiper Blade', ['wiper blade', 'windshield wiper'], 'Electrical'),

        # Transmission & Drivetrain
        5700: ('Clutch Kit', ['clutch kit', 'clutch set'], 'Transmission'),
        5702: ('Clutch Disc', ['clutch disc', 'clutch disk'], 'Transmission'),
        5704: ('Pressure Plate', ['pressure plate', 'clutch cover'], 'Transmission'),
        5706: ('Flywheel', ['flywheel'], 'Transmission'),
        5708: ('Transmission Mount', ['transmission mount', 'trans mount'], 'Transmission'),
        5710: ('U-Joint', ['u-joint', 'universal joint'], 'Transmission'),
        5712: ('Driveshaft', ['driveshaft', 'drive shaft', 'propeller shaft'], 'Transmission'),
        5714: ('Differential Cover', ['differential cover', 'diff cover'], 'Transmission'),
        5716: ('Transfer Case', ['transfer case'], 'Transmission'),

        # HVAC
        5800: ('A/C Compressor', ['a/c compressor', 'ac compressor', 'air conditioning compressor'], 'HVAC'),
        5802: ('A/C Condenser', ['a/c condenser', 'ac condenser'], 'HVAC'),
        5804: ('A/C Evaporator', ['a/c evaporator', 'ac evaporator'], 'HVAC'),
        5806: ('Heater Core', ['heater core'], 'HVAC'),
        5808: ('Cabin Air Filter', ['cabin air filter', 'cabin filter', 'pollen filter'], 'HVAC'),

        # Body & Exterior
        5900: ('Side Mirror', ['side mirror', 'door mirror', 'wing mirror'], 'Body'),
        5902: ('Hood', ['hood', 'bonnet'], 'Body'),
        5904: ('Fender', ['fender'], 'Body'),
        5906: ('Bumper Cover', ['bumper cover', 'front bumper', 'rear bumper'], 'Body'),
        5908: ('Grille', ['grille', 'grill', 'front grille'], 'Body'),
        5910: ('Headlight Assembly', ['headlight assembly', 'headlamp assembly'], 'Body'),
        5912: ('Tail Light Assembly', ['tail light assembly', 'taillight assembly'], 'Body'),
        5914: ('Door Handle', ['door handle'], 'Body'),
        5916: ('Splash Guard', ['splash guard', 'mud flap', 'mud guard'], 'Body'),
    }

    def __init__(self, custom_mappings: Optional[Dict] = None):
        """
        Initialize the PCdb mapper

        Args:
            custom_mappings: Additional custom keyword mappings
        """
        # Build keyword to part type lookup
        self.keyword_lookup: Dict[str, List[int]] = {}

        for part_type_id, (name, keywords, category) in self.PART_TYPES.items():
            for keyword in keywords:
                kw_lower = keyword.lower()
                if kw_lower not in self.keyword_lookup:
                    self.keyword_lookup[kw_lower] = []
                self.keyword_lookup[kw_lower].append(part_type_id)

            # Also add the full name as a keyword
            name_lower = name.lower()
            if name_lower not in self.keyword_lookup:
                self.keyword_lookup[name_lower] = []
            self.keyword_lookup[name_lower].append(part_type_id)

        # Add custom mappings
        if custom_mappings:
            for keyword, part_type_id in custom_mappings.items():
                kw_lower = keyword.lower()
                if kw_lower not in self.keyword_lookup:
                    self.keyword_lookup[kw_lower] = []
                self.keyword_lookup[kw_lower].append(part_type_id)

        # Statistics
        self.stats = {
            'total_lookups': 0,
            'exact_matches': 0,
            'keyword_matches': 0,
            'no_matches': 0
        }

        # Unmatched descriptions for review
        self.unmatched: List[str] = []

    def lookup_part_type(self, description: str) -> MappingResult:
        """
        Look up a part type from description

        Args:
            description: Part description text

        Returns:
            MappingResult with part type mapping
        """
        self.stats['total_lookups'] += 1

        if pd.isna(description) or str(description).strip() == '':
            return MappingResult(original_value='', confidence=0.0, match_type='none')

        description = str(description).strip()
        desc_lower = description.lower()

        # Try exact match on full description
        if desc_lower in self.keyword_lookup:
            part_type_ids = self.keyword_lookup[desc_lower]
            part_type_id = part_type_ids[0]
            name, _, category = self.PART_TYPES[part_type_id]

            self.stats['exact_matches'] += 1
            return MappingResult(
                original_value=description,
                mapped_id=str(part_type_id),
                mapped_name=name,
                confidence=1.0,
                match_type='exact'
            )

        # Try keyword matching
        best_match = None
        best_score = 0

        for keyword, part_type_ids in self.keyword_lookup.items():
            if keyword in desc_lower:
                # Score based on keyword length (longer = more specific = better)
                score = len(keyword)
                if score > best_score:
                    best_score = score
                    best_match = part_type_ids[0]

        if best_match:
            name, _, category = self.PART_TYPES[best_match]

            self.stats['keyword_matches'] += 1
            return MappingResult(
                original_value=description,
                mapped_id=str(best_match),
                mapped_name=name,
                confidence=0.8 if best_score > 5 else 0.6,
                match_type='keyword',
                needs_review=best_score <= 5
            )

        # No match
        self.stats['no_matches'] += 1
        self.unmatched.append(description)
        return MappingResult(
            original_value=description,
            confidence=0.0,
            match_type='none',
            needs_review=True
        )

    def map_dataframe(
        self,
        df: pd.DataFrame,
        description_col: str
    ) -> Tuple[pd.DataFrame, List[ValidationIssue]]:
        """
        Map all part descriptions in a DataFrame to PCdb Part Type IDs

        Args:
            df: DataFrame with part descriptions
            description_col: Column name containing descriptions

        Returns:
            Tuple of (DataFrame with PartTypeID, list of issues)
        """
        logger.info(f"Mapping {len(df)} parts to PCdb")

        df = df.copy()
        issues = []

        df['PartTypeID'] = None
        df['PartTypeName'] = None
        df['PCdb_Confidence'] = None
        df['PCdb_NeedsReview'] = False

        for idx, row in df.iterrows():
            description = row[description_col]
            result = self.lookup_part_type(description)

            df.at[idx, 'PartTypeID'] = result.mapped_id
            df.at[idx, 'PartTypeName'] = result.mapped_name
            df.at[idx, 'PCdb_Confidence'] = result.confidence
            df.at[idx, 'PCdb_NeedsReview'] = result.needs_review

            if result.match_type == 'none':
                issues.append(ValidationIssue(
                    row_number=idx + 2,
                    part_number=str(row.get('Part Number', 'UNKNOWN')),
                    issue_type=IssueType.NO_PCDB_MATCH,
                    severity=Severity.MEDIUM,
                    field=description_col,
                    description=f"No PCdb match for: {description[:50]}...",
                    original_value=str(description)[:100],
                    auto_fixable=False
                ))

        logger.info(f"PCdb mapping complete:")
        logger.info(f"  Exact matches: {self.stats['exact_matches']}")
        logger.info(f"  Keyword matches: {self.stats['keyword_matches']}")
        logger.info(f"  No matches: {self.stats['no_matches']}")

        return df, issues

    def get_part_type_name(self, part_type_id: int) -> Optional[str]:
        """Get part type name by ID"""
        if part_type_id in self.PART_TYPES:
            return self.PART_TYPES[part_type_id][0]
        return None

    def get_category(self, part_type_id: int) -> Optional[str]:
        """Get category for a part type"""
        if part_type_id in self.PART_TYPES:
            return self.PART_TYPES[part_type_id][2]
        return None

    def list_part_types(self, category: Optional[str] = None) -> List[Dict]:
        """List all part types, optionally filtered by category"""
        result = []
        for pt_id, (name, keywords, cat) in self.PART_TYPES.items():
            if category is None or cat.lower() == category.lower():
                result.append({
                    'id': pt_id,
                    'name': name,
                    'category': cat,
                    'keywords': keywords
                })
        return result

    def get_unmatched(self) -> List[str]:
        """Get list of unmatched descriptions"""
        return list(set(self.unmatched))

    def get_stats(self) -> Dict:
        """Get mapping statistics"""
        return self.stats.copy()
