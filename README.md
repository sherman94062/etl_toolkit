# TecAlliance Automotive Data ETL Toolkit

A modern Python toolkit for processing automotive aftermarket catalog data. This toolkit replaces manual Excel workflows with automated, auditable data pipelines.

## 🚀 Features

- **Data Ingestion**: Load and assess customer Excel/CSV files with automatic encoding detection
- **Data Cleansing**: Standardize makes, expand year ranges, parse engines, extract qualifiers
- **Reference Data Mapping**: Map to VCdb (vehicles) and PCdb (part types)
- **Validation**: ACES-compliant validation with detailed error reporting
- **Customer Reports**: Generate fix lists and progress reports
- **Iteration Tracking**: Track progress across multiple validation cycles
- **Audit Logging**: Full audit trail for compliance

## 📊 The Problem This Solves

### Before (Manual Excel Workflow)
1. Receive customer file → 2 hours to assess
2. Clean & standardize → 8-12 hours of VLOOKUP/find-replace
3. VCdb mapping → 6-10 hours of manual lookup
4. Import to PIM → Multiple attempts due to errors
5. Validation analysis → 4-6 hours of pivot tables
6. Customer fix list → Manual documentation
7. Iterate 2-4 times → Weeks of back-and-forth

**Total: 20-40+ hours per catalog**

### After (This Toolkit)
1. `python cli.py assess customer_data.xlsx` → 30 seconds
2. `python cli.py clean customer_data.xlsx` → 2 minutes
3. `python cli.py map cleaned.xlsx` → 1 minute
4. `python cli.py validate mapped.xlsx` → 30 seconds
5. Customer gets actionable fix list immediately
6. Iterate with full tracking

**Total: 5 minutes + automated reports**

## 🛠 Installation

```bash
# Clone or download the toolkit
cd ~/TecAlliance/etl_toolkit

# Install dependencies
pip install -r requirements.txt

# Generate sample data (optional)
python sample_data/generate_sample_data.py
```

## 📖 Quick Start

### Option 1: Full Pipeline (Recommended)

Run the entire process with a single command:

```bash
python cli.py full-pipeline customer_data.xlsx --output-dir ./output
```

This will:
1. Assess the input file
2. Clean and standardize data
3. Map to VCdb/PCdb
4. Validate against ACES standards
5. Generate all reports
6. Track the iteration

### Option 2: Step-by-Step

```bash
# Step 1: Assess the file
python cli.py assess Catalog_2024_FINAL_v3_NEW.xlsx

# Step 2: Clean and standardize
python cli.py clean Catalog_2024_FINAL_v3_NEW.xlsx --output Catalog_CLEANED.xlsx

# Step 3: Map to reference data
python cli.py map Catalog_CLEANED.xlsx --output Catalog_MAPPED.xlsx

# Step 4: Validate
python cli.py validate Catalog_MAPPED.xlsx

# Step 5: Analyze validation reports
python cli.py analyze-report Assessment_Report.xlsx
```

### Option 3: Python API

```python
from src.ingestion import DataIngester
from src.cleansing import DataCleaner
from src.mapping import MappingEngine
from src.validation import ACESValidator, CustomerReportGenerator

# Load data
ingester = DataIngester()
df = ingester.load_excel('customer_data.xlsx', sheet_name='Applications')

# Clean
cleaner = DataCleaner()
cleaned_df, quality_report = cleaner.clean(df)

# Map
mapper = MappingEngine()
mapped_df, map_report = mapper.map_data(cleaned_df)

# Validate
validator = ACESValidator()
validated_df, val_report = validator.validate(mapped_df)

# Generate customer report
generator = CustomerReportGenerator()
generator.generate_fix_list(val_report, 'fix_list.md')
generator.generate_excel_report(val_report, 'customer_report.xlsx', mapped_df)
```

## 📁 Project Structure

```
etl_toolkit/
├── cli.py                    # Command-line interface
├── requirements.txt          # Python dependencies
├── README.md                 # This file
├── config/
│   └── default_config.yaml   # Default configuration
├── sample_data/
│   ├── generate_sample_data.py
│   ├── Catalog_2024_FINAL_v3_NEW.xlsx
│   └── Assessment_Report.xlsx
├── src/
│   ├── __init__.py
│   ├── ingestion/            # Data loading & assessment
│   │   ├── assessor.py
│   │   └── ingester.py
│   ├── cleansing/            # Data standardization
│   │   ├── standardizers.py  # Make/Model standardization
│   │   ├── year_expander.py  # Year range expansion
│   │   ├── engine_parser.py  # Engine description parsing
│   │   ├── qualifier_extractor.py  # Qualifier extraction
│   │   └── cleaner.py        # Main cleaning pipeline
│   ├── mapping/              # Reference data mapping
│   │   ├── vcdb_mapper.py    # VCdb vehicle mapping
│   │   ├── pcdb_mapper.py    # PCdb part type mapping
│   │   └── mapping_engine.py # Orchestration
│   ├── validation/           # ACES validation
│   │   ├── aces_validator.py
│   │   ├── report_analyzer.py
│   │   └── customer_report.py
│   ├── tracking/             # Progress & audit
│   │   ├── iteration_tracker.py
│   │   ├── version_comparer.py
│   │   └── audit_logger.py
│   └── utils/
│       ├── models.py         # Data models
│       └── logging_config.py # Logging setup
└── output/                   # Generated files
```

## 🔧 Capabilities

### Data Cleansing

| Feature | Description |
|---------|-------------|
| Make Standardization | `Chevy` → `CHEVROLET`, `merc` → `MERCEDES-BENZ` |
| Year Range Expansion | `2015-2020` → 6 individual rows |
| Engine Parsing | `5.3L V8 EcoTec3` → displacement, config, brand |
| Qualifier Extraction | `4WD only, HD pkg` → structured qualifiers |

### Mapping

| Feature | Description |
|---------|-------------|
| VCdb Mapping | Year/Make/Model → BaseVehicle ID |
| PCdb Mapping | Part descriptions → Part Type IDs |
| Fuzzy Matching | Handle misspellings and variations |
| Manual Overrides | Learn from corrections |

### Validation

| Check | Severity |
|-------|----------|
| Missing required fields | CRITICAL |
| Invalid BaseVehicle ID | HIGH |
| Duplicate applications | HIGH |
| Overlapping applications | MEDIUM |
| Invalid qualifiers | MEDIUM |

### Reporting

- **Assessment Report**: File structure, column analysis, recommendations
- **Fix List**: Prioritized customer action items
- **Mapping Report**: Auto-mapped vs needs review
- **Progress Report**: Track iterations toward clean data
- **Audit Log**: Full processing history

## 📈 Typical Workflow

```
Customer sends "Catalog_2024_FINAL_v3_NEW.xlsx"
                    │
                    ▼
            ┌───────────────┐
            │   ASSESS      │  ← Understand the data
            └───────┬───────┘
                    │
                    ▼
            ┌───────────────┐
            │    CLEAN      │  ← Standardize & expand
            └───────┬───────┘
                    │
                    ▼
            ┌───────────────┐
            │     MAP       │  ← VCdb/PCdb IDs
            └───────┬───────┘
                    │
                    ▼
            ┌───────────────┐
            │   VALIDATE    │  ← ACES compliance
            └───────┬───────┘
                    │
                    ▼
            ┌───────────────┐
            │   REPORT      │  ← Customer fix list
            └───────┬───────┘
                    │
        ┌───────────┴───────────┐
        ▼                       ▼
   Clean? ───YES───►  Import to PIM
        │
        NO
        │
        ▼
   Customer fixes → Re-validate (iterate)
```

## 🎯 Results

| Metric | Manual | Automated |
|--------|--------|-----------|
| Initial assessment | 2 hours | 30 seconds |
| Cleaning | 8-12 hours | 2 minutes |
| Mapping | 6-10 hours | 1 minute |
| Validation analysis | 4-6 hours | 30 seconds |
| Customer report | 1-2 hours | Automatic |
| **Total** | **20-40 hours** | **< 10 minutes** |

## 📝 License

Internal TecAlliance tool. Contact Data Operations for usage.

## 🤝 Contributing

1. Create a feature branch
2. Add tests for new functionality
3. Submit for code review
4. Merge after approval

---

*Built to replace 20+ hours of manual Excel work with reliable, repeatable automation.*
