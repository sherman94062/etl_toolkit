"""
Data Ingestion Module
=====================

Handles loading and initial assessment of customer data files.

Usage:
    from src.ingestion import DataIngester

    ingester = DataIngester()
    assessment = ingester.assess_file("customer_data.xlsx")
    df = ingester.load_sheet("customer_data.xlsx", "Applications")
"""

from .ingester import DataIngester
from .assessor import FileAssessor

__all__ = ['DataIngester', 'FileAssessor']
