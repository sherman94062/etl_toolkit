#!/usr/bin/env python3
"""
TecAlliance ETL Toolkit CLI
===========================

Command-line interface for the automotive data ETL toolkit.

Usage:
    python cli.py assess <input_file>
    python cli.py clean <input_file> [--output <output_file>]
    python cli.py map <input_file> [--output <output_file>]
    python cli.py validate <input_file>
    python cli.py analyze-report <report_file>
    python cli.py full-pipeline <input_file> [--output-dir <dir>]
"""

import argparse
import sys
from pathlib import Path
from datetime import datetime

# Add src to path
sys.path.insert(0, str(Path(__file__).parent))

from src.utils.logging_config import setup_logging, get_logger
from src.ingestion import DataIngester, FileAssessor
from src.ingestion.assessor import generate_assessment_report
from src.cleansing import DataCleaner
from src.mapping import MappingEngine
from src.validation import ACESValidator, ValidationReportAnalyzer, CustomerReportGenerator
from src.tracking import IterationTracker, AuditLogger


def cmd_assess(args):
    """Assess a customer data file"""
    logger = get_logger(__name__)
    logger.info(f"Assessing file: {args.input_file}")

    ingester = DataIngester()
    assessment = ingester.assess_file(args.input_file)

    # Print summary
    print("\n" + "=" * 60)
    print("FILE ASSESSMENT SUMMARY")
    print("=" * 60)
    print(f"File: {Path(args.input_file).name}")
    print(f"Size: {assessment.file_size_mb:.2f} MB")
    print(f"Sheets: {assessment.sheet_count}")
    print(f"Total Rows: {assessment.total_rows:,}")
    print(f"Estimated Processing Time: {assessment.estimated_processing_time}")

    print("\nSheets:")
    for sheet in assessment.sheets:
        purpose = f" ({sheet.detected_purpose})" if sheet.detected_purpose else ""
        print(f"  - {sheet.name}: {sheet.row_count:,} rows, {sheet.column_count} columns{purpose}")

    if assessment.recommendations:
        print("\nRecommendations:")
        for i, rec in enumerate(assessment.recommendations, 1):
            print(f"  {i}. {rec}")

    # Generate report if requested
    if args.output:
        generate_assessment_report(assessment, args.output)
        print(f"\nReport saved to: {args.output}")


def cmd_clean(args):
    """Clean and standardize data"""
    logger = get_logger(__name__)
    logger.info(f"Cleaning file: {args.input_file}")

    # Load data
    ingester = DataIngester()
    df = ingester.load_file(args.input_file, sheet_name=args.sheet)

    # Clean
    cleaner = DataCleaner({
        'expand_years': not args.no_expand_years,
        'parse_engines': not args.no_parse_engines,
        'extract_qualifiers': not args.no_extract_qualifiers
    })

    # Determine output path
    if args.output:
        output_path = args.output
    else:
        input_path = Path(args.input_file)
        output_path = str(input_path.parent / f"{input_path.stem}_CLEANED.xlsx")

    cleaned_df, quality_report = cleaner.clean(df, output_path=output_path)

    # Print summary
    print("\n" + "=" * 60)
    print("CLEANING COMPLETE")
    print("=" * 60)
    print(f"Input records: {quality_report.total_records:,}")
    print(f"Output records: {len(cleaned_df):,}")
    print(f"Quality score: {quality_report.quality_score:.1f}%")
    print(f"Issues found: {len(quality_report.issues)}")
    print(f"Output saved to: {output_path}")

    # Save review report
    review_path = str(Path(output_path).parent / f"{Path(output_path).stem}_REVIEW.md")
    cleaner.save_review_report(review_path)
    print(f"Review report saved to: {review_path}")


def cmd_map(args):
    """Map data to VCdb/PCdb reference data"""
    logger = get_logger(__name__)
    logger.info(f"Mapping file: {args.input_file}")

    # Load data
    ingester = DataIngester()
    df = ingester.load_file(args.input_file, sheet_name=args.sheet)

    # Map
    engine = MappingEngine()
    mapped_df, quality_report = engine.map_data(df)

    # Determine output path
    if args.output:
        output_path = args.output
    else:
        input_path = Path(args.input_file)
        output_path = str(input_path.parent / f"{input_path.stem}_MAPPED.xlsx")

    mapped_df.to_excel(output_path, index=False)

    # Print summary
    print("\n" + "=" * 60)
    print("MAPPING COMPLETE")
    print("=" * 60)
    print(f"Records processed: {len(df):,}")
    print(f"Quality score: {quality_report.quality_score:.1f}%")
    print(f"Output saved to: {output_path}")

    # Generate mapping report
    report_path = str(Path(output_path).parent / f"{Path(output_path).stem}_MAPPING_REPORT.md")
    engine.generate_mapping_report(report_path)
    print(f"Mapping report saved to: {report_path}")


def cmd_validate(args):
    """Validate ACES data"""
    logger = get_logger(__name__)
    logger.info(f"Validating file: {args.input_file}")

    # Load data
    ingester = DataIngester()
    df = ingester.load_file(args.input_file, sheet_name=args.sheet)

    # Validate
    validator = ACESValidator()
    validated_df, quality_report = validator.validate(df)

    # Print summary
    print("\n" + "=" * 60)
    print("VALIDATION COMPLETE")
    print("=" * 60)
    stats = validator.get_stats()
    print(f"Total records: {stats['total_records']:,}")
    print(f"Valid records: {stats['valid_records']:,}")
    print(f"Records with errors: {stats['records_with_errors']:,}")
    print(f"Records with warnings: {stats['records_with_warnings']:,}")

    # Generate customer report
    if args.output:
        output_path = args.output
    else:
        input_path = Path(args.input_file)
        output_path = str(input_path.parent / f"{input_path.stem}_FIX_LIST.md")

    generator = CustomerReportGenerator()
    generator.generate_fix_list(quality_report, output_path)
    print(f"\nFix list saved to: {output_path}")

    # Generate Excel report
    excel_path = output_path.replace('.md', '.xlsx')
    generator.generate_excel_report(quality_report, excel_path, df)
    print(f"Excel report saved to: {excel_path}")


def cmd_analyze_report(args):
    """Analyze a validation report"""
    logger = get_logger(__name__)
    logger.info(f"Analyzing report: {args.report_file}")

    analyzer = ValidationReportAnalyzer()
    analyzer.load_report(args.report_file)
    analysis = analyzer.analyze()

    # Print summary
    print("\n" + "=" * 60)
    print("VALIDATION REPORT ANALYSIS")
    print("=" * 60)

    summary = analysis['summary']
    print(f"Total issues: {summary['total_issues']:,}")
    print(f"Unique parts affected: {summary['unique_parts_affected']:,}")

    print("\nBy Severity:")
    for severity, count in analysis['by_severity'].items():
        print(f"  {severity}: {count}")

    print("\nBy Issue Type:")
    for issue_type, info in analysis['by_issue_type'].items():
        print(f"  {issue_type}: {info['count']} ({info['percentage']:.1f}%)")

    print("\nPrioritized Actions:")
    for priority in analysis['priorities'][:10]:
        print(f"  {priority.priority_rank}. {priority.issue_type}: {priority.count} issues ({priority.estimated_fix_time})")

    print(f"\nEstimated total fix time: {analysis['time_estimate']['formatted']}")

    if analysis['patterns']:
        print("\nPatterns Detected:")
        for pattern in analysis['patterns']:
            print(f"  - {pattern['description']}")


def cmd_full_pipeline(args):
    """Run the full ETL pipeline"""
    logger = get_logger(__name__)
    logger.info(f"Running full pipeline on: {args.input_file}")

    # Setup output directory
    if args.output_dir:
        output_dir = Path(args.output_dir)
    else:
        output_dir = Path(args.input_file).parent / 'etl_output'
    output_dir.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')

    # Initialize tracking
    project_name = Path(args.input_file).stem
    tracker = IterationTracker(project_name, str(output_dir / 'iterations'))
    audit = AuditLogger(project_name, str(output_dir / 'audit'))

    print("\n" + "=" * 60)
    print("FULL ETL PIPELINE")
    print("=" * 60)

    # Step 1: Assess
    print("\n--- Step 1: Assessment ---")
    ingester = DataIngester()
    assessment = ingester.assess_file(args.input_file)
    audit.log_ingest(args.input_file, {'rows': assessment.total_rows, 'sheets': assessment.sheet_count})

    assessment_report = output_dir / f"01_assessment_{timestamp}.md"
    generate_assessment_report(assessment, str(assessment_report))
    print(f"Assessment saved to: {assessment_report}")

    # Load the applications sheet
    # Auto-detect the best sheet if not specified
    if args.sheet:
        df = ingester.load_file(args.input_file, sheet_name=args.sheet)
    else:
        # Try to find the applications sheet automatically
        data = ingester.load_file(args.input_file)
        if isinstance(data, dict):
            # Multiple sheets - find the best one
            best_sheet = None
            best_rows = 0

            # Priority: look for "Applications" or sheet with most rows
            for sheet_name, sheet_df in data.items():
                if 'application' in sheet_name.lower():
                    best_sheet = sheet_name
                    break
                if len(sheet_df) > best_rows:
                    best_rows = len(sheet_df)
                    best_sheet = sheet_name

            if best_sheet:
                df = data[best_sheet]
                print(f"Auto-selected sheet: '{best_sheet}'")
            else:
                raise ValueError("Could not determine which sheet to process. Use --sheet to specify.")
        else:
            df = data

    print(f"Loaded {len(df)} records")

    # Step 2: Clean
    print("\n--- Step 2: Cleaning ---")
    cleaner = DataCleaner()
    cleaned_output = output_dir / f"02_cleaned_{timestamp}.xlsx"
    cleaned_df, clean_report = cleaner.clean(df, output_path=str(cleaned_output))
    audit.log_clean("Data cleaned", {'input_rows': len(df), 'output_rows': len(cleaned_df)})
    print(f"Cleaned data saved to: {cleaned_output}")
    print(f"Quality score: {clean_report.quality_score:.1f}%")

    # Save review report
    review_report = output_dir / f"02_review_{timestamp}.md"
    cleaner.save_review_report(str(review_report))

    # Step 3: Map
    print("\n--- Step 3: Mapping ---")
    mapper = MappingEngine()
    mapped_output = output_dir / f"03_mapped_{timestamp}.xlsx"
    mapped_df, map_report = mapper.map_data(cleaned_df)
    mapped_df.to_excel(mapped_output, index=False)
    audit.log_map("Data mapped", mapper.get_manual_review_items())
    print(f"Mapped data saved to: {mapped_output}")
    print(f"Quality score: {map_report.quality_score:.1f}%")

    # Save mapping report
    mapping_report = output_dir / f"03_mapping_report_{timestamp}.md"
    mapper.generate_mapping_report(str(mapping_report))

    # Step 4: Validate
    print("\n--- Step 4: Validation ---")
    validator = ACESValidator()
    validated_df, val_report = validator.validate(mapped_df)
    validated_output = output_dir / f"04_validated_{timestamp}.xlsx"
    validated_df.to_excel(validated_output, index=False)
    audit.log_validate("Data validated", validator.get_stats())
    print(f"Validated data saved to: {validated_output}")

    # Generate customer reports
    report_gen = CustomerReportGenerator()
    fix_list = output_dir / f"04_fix_list_{timestamp}.md"
    report_gen.generate_fix_list(val_report, str(fix_list))
    print(f"Fix list saved to: {fix_list}")

    excel_report = output_dir / f"04_customer_report_{timestamp}.xlsx"
    report_gen.generate_excel_report(val_report, str(excel_report), mapped_df)
    print(f"Excel report saved to: {excel_report}")

    # Track iteration
    tracker.start_iteration(args.input_file, val_report)
    progress_report = output_dir / f"progress_report_{timestamp}.md"
    tracker.generate_progress_report(str(progress_report))

    # Generate audit report
    audit_report = output_dir / f"audit_{timestamp}.md"
    audit.generate_audit_report(str(audit_report))

    # Final summary
    print("\n" + "=" * 60)
    print("PIPELINE COMPLETE")
    print("=" * 60)
    print(f"Output directory: {output_dir}")
    print(f"\nFiles generated:")
    for f in sorted(output_dir.glob(f"*{timestamp}*")):
        print(f"  - {f.name}")

    print(f"\nQuality Summary:")
    print(f"  Input records: {len(df):,}")
    print(f"  Output records: {len(validated_df):,}")
    print(f"  Final quality score: {val_report.quality_score:.1f}%")
    print(f"  Issues to fix: {len(val_report.issues)}")


def main():
    parser = argparse.ArgumentParser(
        description='TecAlliance Automotive Data ETL Toolkit',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
    python cli.py assess customer_data.xlsx
    python cli.py clean customer_data.xlsx --output cleaned.xlsx
    python cli.py map cleaned.xlsx --output mapped.xlsx
    python cli.py validate mapped.xlsx
    python cli.py analyze-report validation_report.xlsx
    python cli.py full-pipeline customer_data.xlsx --output-dir ./output

For more information, see the documentation.
        """
    )

    subparsers = parser.add_subparsers(dest='command', help='Available commands')

    # Assess command
    assess_parser = subparsers.add_parser('assess', help='Assess a customer data file')
    assess_parser.add_argument('input_file', help='Input file to assess')
    assess_parser.add_argument('--output', '-o', help='Output report path')

    # Clean command
    clean_parser = subparsers.add_parser('clean', help='Clean and standardize data')
    clean_parser.add_argument('input_file', help='Input file to clean')
    clean_parser.add_argument('--output', '-o', help='Output file path')
    clean_parser.add_argument('--sheet', '-s', help='Sheet name to process')
    clean_parser.add_argument('--no-expand-years', action='store_true', help='Skip year range expansion')
    clean_parser.add_argument('--no-parse-engines', action='store_true', help='Skip engine parsing')
    clean_parser.add_argument('--no-extract-qualifiers', action='store_true', help='Skip qualifier extraction')

    # Map command
    map_parser = subparsers.add_parser('map', help='Map data to VCdb/PCdb')
    map_parser.add_argument('input_file', help='Input file to map')
    map_parser.add_argument('--output', '-o', help='Output file path')
    map_parser.add_argument('--sheet', '-s', help='Sheet name to process')

    # Validate command
    validate_parser = subparsers.add_parser('validate', help='Validate ACES data')
    validate_parser.add_argument('input_file', help='Input file to validate')
    validate_parser.add_argument('--output', '-o', help='Output report path')
    validate_parser.add_argument('--sheet', '-s', help='Sheet name to process')

    # Analyze report command
    analyze_parser = subparsers.add_parser('analyze-report', help='Analyze a validation report')
    analyze_parser.add_argument('report_file', help='Validation report to analyze')

    # Full pipeline command
    pipeline_parser = subparsers.add_parser('full-pipeline', help='Run the full ETL pipeline')
    pipeline_parser.add_argument('input_file', help='Input file to process')
    pipeline_parser.add_argument('--output-dir', '-d', help='Output directory')
    pipeline_parser.add_argument('--sheet', '-s', help='Sheet name to process')

    # Parse arguments
    args = parser.parse_args()

    # Setup logging
    setup_logging(log_to_file=True, log_to_console=True)

    # Execute command
    if args.command == 'assess':
        cmd_assess(args)
    elif args.command == 'clean':
        cmd_clean(args)
    elif args.command == 'map':
        cmd_map(args)
    elif args.command == 'validate':
        cmd_validate(args)
    elif args.command == 'analyze-report':
        cmd_analyze_report(args)
    elif args.command == 'full-pipeline':
        cmd_full_pipeline(args)
    else:
        parser.print_help()


if __name__ == '__main__':
    main()
