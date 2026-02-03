"""
Data Ingestion Module
=====================

Load customer data files with proper encoding detection,
type inference, and initial data profiling.
"""

import pandas as pd
from pathlib import Path
from typing import Dict, List, Optional, Union, Tuple
import chardet
import re

from ..utils.logging_config import get_logger
from ..utils.models import FileAssessment, DataQualityReport
from .assessor import FileAssessor, generate_assessment_report

logger = get_logger(__name__)


class DataIngester:
    """
    Load and prepare customer data files for processing

    Handles:
    - Multiple file formats (Excel, CSV)
    - Encoding detection
    - Column name normalization
    - Initial data type inference
    """

    def __init__(self, config: Optional[Dict] = None):
        """
        Initialize the data ingester

        Args:
            config: Optional configuration dictionary
        """
        self.config = config or {}
        self.assessor = FileAssessor()
        self._loaded_files: Dict[str, pd.ExcelFile] = {}

    def assess_file(self, file_path: str, output_report: Optional[str] = None) -> FileAssessment:
        """
        Assess a file before loading

        Args:
            file_path: Path to the data file
            output_report: Optional path for markdown report

        Returns:
            FileAssessment with detailed analysis
        """
        assessment = self.assessor.assess_file(file_path)

        if output_report:
            generate_assessment_report(assessment, output_report)

        return assessment

    def load_excel(
        self,
        file_path: str,
        sheet_name: Optional[Union[str, int]] = None,
        normalize_columns: bool = True,
        infer_types: bool = True
    ) -> Union[pd.DataFrame, Dict[str, pd.DataFrame]]:
        """
        Load an Excel file or specific sheet

        Args:
            file_path: Path to Excel file
            sheet_name: Specific sheet to load (None = all sheets)
            normalize_columns: Whether to normalize column names
            infer_types: Whether to infer proper data types

        Returns:
            DataFrame or dict of DataFrames (if loading all sheets)
        """
        path = Path(file_path)
        logger.info(f"Loading Excel file: {path.name}")

        # Cache Excel file object for multiple sheet reads
        if file_path not in self._loaded_files:
            self._loaded_files[file_path] = pd.ExcelFile(file_path)

        xl = self._loaded_files[file_path]

        if sheet_name is not None:
            # Load single sheet
            df = pd.read_excel(xl, sheet_name=sheet_name)
            if normalize_columns:
                df = self._normalize_columns(df)
            if infer_types:
                df = self._infer_types(df)
            logger.info(f"  Loaded sheet '{sheet_name}': {len(df)} rows, {len(df.columns)} columns")
            return df
        else:
            # Load all sheets
            result = {}
            for name in xl.sheet_names:
                df = pd.read_excel(xl, sheet_name=name)
                if normalize_columns:
                    df = self._normalize_columns(df)
                if infer_types:
                    df = self._infer_types(df)
                result[name] = df
                logger.info(f"  Loaded sheet '{name}': {len(df)} rows")
            return result

    def load_csv(
        self,
        file_path: str,
        encoding: Optional[str] = None,
        normalize_columns: bool = True,
        infer_types: bool = True
    ) -> pd.DataFrame:
        """
        Load a CSV file with automatic encoding detection

        Args:
            file_path: Path to CSV file
            encoding: Specific encoding (auto-detected if None)
            normalize_columns: Whether to normalize column names
            infer_types: Whether to infer proper data types

        Returns:
            DataFrame
        """
        path = Path(file_path)
        logger.info(f"Loading CSV file: {path.name}")

        # Detect encoding if not specified
        if encoding is None:
            encoding = self._detect_encoding(file_path)
            logger.info(f"  Detected encoding: {encoding}")

        df = pd.read_csv(file_path, encoding=encoding)

        if normalize_columns:
            df = self._normalize_columns(df)
        if infer_types:
            df = self._infer_types(df)

        logger.info(f"  Loaded: {len(df)} rows, {len(df.columns)} columns")
        return df

    def load_file(
        self,
        file_path: str,
        **kwargs
    ) -> Union[pd.DataFrame, Dict[str, pd.DataFrame]]:
        """
        Load any supported file type (auto-detects format)

        Args:
            file_path: Path to data file
            **kwargs: Additional arguments passed to specific loader

        Returns:
            DataFrame or dict of DataFrames
        """
        path = Path(file_path)
        suffix = path.suffix.lower()

        if suffix in ['.xlsx', '.xls', '.xlsm']:
            return self.load_excel(file_path, **kwargs)
        elif suffix == '.csv':
            return self.load_csv(file_path, **kwargs)
        else:
            raise ValueError(f"Unsupported file format: {suffix}")

    def _detect_encoding(self, file_path: str) -> str:
        """Detect file encoding using chardet"""
        with open(file_path, 'rb') as f:
            result = chardet.detect(f.read(10000))  # Read first 10KB
        return result['encoding'] or 'utf-8'

    def _normalize_columns(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Normalize column names for consistency

        - Strip whitespace
        - Replace special characters
        - Convert to consistent case
        """
        new_columns = {}
        for col in df.columns:
            # Convert to string and clean
            new_col = str(col).strip()
            # Keep original case but clean up special chars
            new_col = re.sub(r'\s+', ' ', new_col)  # Normalize whitespace
            new_col = new_col.strip()
            new_columns[col] = new_col

        df = df.rename(columns=new_columns)

        # Log any changes
        changes = [(old, new) for old, new in new_columns.items() if str(old) != new]
        if changes:
            logger.info(f"  Normalized {len(changes)} column names")

        return df

    def _infer_types(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Infer and convert proper data types

        - Detect numeric columns stored as strings
        - Detect date columns
        - Handle year columns specially (keep as int, not float)
        """
        for col in df.columns:
            col_lower = col.lower()

            # Skip if already non-object type
            if df[col].dtype != 'object':
                # Handle year columns - convert float to int
                if 'year' in col_lower and df[col].dtype == 'float64':
                    df[col] = df[col].fillna(0).astype(int).replace(0, pd.NA)
                continue

            # Skip empty columns
            non_null = df[col].dropna()
            if len(non_null) == 0:
                continue

            # Try to infer type from sample
            sample = non_null.head(100)

            # Check if numeric
            try:
                numeric = pd.to_numeric(sample, errors='coerce')
                if numeric.notna().sum() / len(sample) > 0.8:  # 80% parseable as numeric
                    df[col] = pd.to_numeric(df[col], errors='coerce')

                    # Convert year columns to int
                    if 'year' in col_lower:
                        df[col] = df[col].fillna(0).astype(int).replace(0, pd.NA)

                    continue
            except Exception:
                pass

            # Check if date
            if 'date' in col_lower:
                try:
                    df[col] = pd.to_datetime(df[col], errors='coerce')
                except Exception:
                    pass

        return df

    def merge_sheets(
        self,
        dataframes: Dict[str, pd.DataFrame],
        key_column: str,
        sheets_to_merge: Optional[List[str]] = None
    ) -> pd.DataFrame:
        """
        Merge multiple sheets on a common key

        Args:
            dataframes: Dict of sheet name -> DataFrame
            key_column: Column to merge on
            sheets_to_merge: Specific sheets to merge (None = all)

        Returns:
            Merged DataFrame
        """
        sheets = sheets_to_merge or list(dataframes.keys())

        if len(sheets) < 2:
            raise ValueError("Need at least 2 sheets to merge")

        # Start with first sheet
        result = dataframes[sheets[0]].copy()
        logger.info(f"Starting merge with '{sheets[0]}': {len(result)} rows")

        # Merge remaining sheets
        for sheet_name in sheets[1:]:
            df = dataframes[sheet_name]
            if key_column not in df.columns:
                logger.warning(f"  Sheet '{sheet_name}' missing key column '{key_column}', skipping")
                continue

            # Identify new columns
            new_cols = [c for c in df.columns if c not in result.columns or c == key_column]
            df_subset = df[new_cols]

            result = result.merge(df_subset, on=key_column, how='left')
            logger.info(f"  Merged '{sheet_name}': now {len(result)} rows, {len(result.columns)} columns")

        return result

    def profile_data(self, df: pd.DataFrame) -> Dict:
        """
        Generate a data profile summary

        Returns dict with statistics about each column
        """
        profile = {
            'row_count': len(df),
            'column_count': len(df.columns),
            'columns': {}
        }

        for col in df.columns:
            col_profile = {
                'dtype': str(df[col].dtype),
                'null_count': int(df[col].isna().sum()),
                'null_percent': f"{df[col].isna().mean() * 100:.1f}%",
                'unique_count': int(df[col].nunique()),
            }

            # Add type-specific stats
            if pd.api.types.is_numeric_dtype(df[col]):
                col_profile['min'] = float(df[col].min()) if not pd.isna(df[col].min()) else None
                col_profile['max'] = float(df[col].max()) if not pd.isna(df[col].max()) else None
                col_profile['mean'] = float(df[col].mean()) if not pd.isna(df[col].mean()) else None
            else:
                # Sample values for non-numeric
                col_profile['sample_values'] = df[col].dropna().head(5).tolist()

            profile['columns'][col] = col_profile

        return profile
