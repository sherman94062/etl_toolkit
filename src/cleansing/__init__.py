"""
Data Cleansing Module
=====================

Standardize and clean automotive catalog data.

Components:
    - MakeStandardizer: Standardize vehicle make names
    - YearRangeExpander: Expand year ranges into individual rows
    - EngineParser: Parse and standardize engine descriptions
    - QualifierExtractor: Extract qualifiers from notes fields
    - DataCleaner: Main cleansing pipeline
"""

from .standardizers import MakeStandardizer, ModelStandardizer
from .year_expander import YearRangeExpander
from .engine_parser import EngineParser
from .qualifier_extractor import QualifierExtractor
from .cleaner import DataCleaner

__all__ = [
    'MakeStandardizer',
    'ModelStandardizer',
    'YearRangeExpander',
    'EngineParser',
    'QualifierExtractor',
    'DataCleaner'
]
