"""
VCdb/PCdb Mapping Module
========================

Map customer data to industry standard reference databases:
- VCdb (Vehicle Configuration Database) - Vehicle identification
- PCdb (Parts Categorization Database) - Part types
- Qdb (Qualifier Database) - Application qualifiers

Components:
    - VCdbMapper: Map to VCdb BaseVehicle IDs
    - PCdbMapper: Map to PCdb Part Types
    - MappingEngine: Orchestrate all mappings
"""

from .vcdb_mapper import VCdbMapper
from .pcdb_mapper import PCdbMapper
from .mapping_engine import MappingEngine

__all__ = ['VCdbMapper', 'PCdbMapper', 'MappingEngine']
