"""
Sample Data Generator
=====================

Generate realistic sample automotive catalog data for testing the ETL toolkit.
"""

import pandas as pd
import numpy as np
from pathlib import Path
import random
from datetime import datetime

# Set random seed for reproducibility
random.seed(42)
np.random.seed(42)


def generate_customer_catalog(output_path: str, num_rows: int = 4200):
    """
    Generate a realistic customer catalog file with intentional data quality issues.

    This simulates: "Catalog_2024_FINAL_v3_NEW.xlsx"
    """
    print(f"Generating sample catalog with {num_rows} rows...")

    # Define base data
    makes = {
        'standard': ['CHEVROLET', 'FORD', 'TOYOTA', 'HONDA', 'RAM', 'GMC', 'NISSAN', 'JEEP'],
        'non_standard': ['Chevy', 'chevy', 'CHEV', 'Ford Motor', 'toyota', 'HYNDAI', 'Infinity']
    }

    models = {
        'CHEVROLET': ['Silverado 1500', 'Silverado 2500HD', 'Colorado', 'Tahoe', 'Camaro', 'Malibu'],
        'FORD': ['F-150', 'F-250', 'F150', 'Mustang', 'Explorer', 'Escape', 'Ranger'],
        'TOYOTA': ['Camry', 'Corolla', 'RAV4', 'Tacoma', 'Tundra', '4Runner'],
        'HONDA': ['Accord', 'Civic', 'CR-V', 'Pilot', 'Odyssey'],
        'RAM': ['1500', '2500', '3500'],
        'GMC': ['Sierra 1500', 'Sierra 2500HD', 'Canyon', 'Yukon'],
        'NISSAN': ['Altima', 'Sentra', 'Rogue', 'Titan', 'Frontier'],
        'JEEP': ['Wrangler', 'Grand Cherokee', 'Cherokee', 'Gladiator'],
    }

    engines = {
        'standard': ['5.3L V8', '3.5L V6', '2.0L I4', '6.2L V8', '3.6L V6', '2.5L I4'],
        'non_standard': ['5.3 V8', 'V8 5.3L', '5.3', '3.5L', 'V6 3.5L EcoBoost', '2.0L 4-Cyl Turbo']
    }

    part_types = [
        ('Brake Pad Set', 'BP'),
        ('Brake Rotor', 'BR'),
        ('Oil Filter', 'OF'),
        ('Air Filter', 'AF'),
        ('Spark Plug', 'SP'),
        ('Shock Absorber', 'SA'),
        ('Control Arm', 'CA'),
        ('Tie Rod End', 'TR'),
        ('CV Axle', 'CV'),
        ('Water Pump', 'WP'),
        ('Alternator', 'AL'),
        ('Starter Motor', 'SM'),
        ('Fuel Pump', 'FP'),
        ('Oxygen Sensor', 'O2'),
        ('Ignition Coil', 'IC'),
    ]

    notes_options = [
        '', '', '',  # Many empty
        '4WD only',
        '2WD only',
        'AWD',
        'HD package',
        'With towing package',
        'Without towing pkg',
        'Crew Cab',
        'Extended Cab',
        'Regular Cab',
        'With heavy duty suspension',
        '4WD, HD package',
        'Front position',
        'Rear position',
        'Left side',
        'Right side',
    ]

    # Generate applications data
    applications = []
    part_counter = {}

    for i in range(num_rows):
        # Choose make (80% standard, 20% non-standard)
        if random.random() < 0.8:
            make = random.choice(makes['standard'])
        else:
            make = random.choice(makes['non_standard'])

        # Normalize make for model lookup
        make_lookup = make.upper()
        if 'CHEVY' in make_lookup or 'CHEV' in make_lookup:
            make_lookup = 'CHEVROLET'
        elif 'FORD' in make_lookup:
            make_lookup = 'FORD'
        elif 'TOYOTA' in make_lookup:
            make_lookup = 'TOYOTA'
        elif 'HYNDAI' in make_lookup or 'HYUNDAI' in make_lookup:
            make_lookup = 'HONDA'  # Use Honda models for Hyundai
        elif 'INFINITY' in make_lookup:
            make_lookup = 'NISSAN'

        # Choose model
        model_options = models.get(make_lookup, ['Unknown Model'])
        model = random.choice(model_options)

        # Generate year (80% single year, 20% year range)
        if random.random() < 0.8:
            year = random.randint(2010, 2024)
            year_str = str(year)
        else:
            start_year = random.randint(2010, 2020)
            end_year = start_year + random.randint(2, 5)
            # Various formats
            if random.random() < 0.5:
                year_str = f"{start_year}-{end_year}"
            else:
                year_str = f"{start_year % 100}-{end_year % 100}"

        # Choose engine (70% standard, 30% non-standard)
        if random.random() < 0.7:
            engine = random.choice(engines['standard'])
        else:
            engine = random.choice(engines['non_standard'])

        # Choose part type and generate part number
        part_type, prefix = random.choice(part_types)
        part_counter[prefix] = part_counter.get(prefix, 1000) + 1
        part_number = f"{prefix}-{part_counter[prefix]}"

        # Choose notes
        notes = random.choice(notes_options)

        # Add some intentional quality issues
        quantity = random.choice([1, 1, 1, 2, 4])  # Mostly 1

        applications.append({
            'Part Number': part_number,
            'Description': part_type,
            'Year': year_str,
            'Make': make,
            'Model': model,
            'Engine': engine,
            'Notes': notes,
            'Quantity': quantity,
            'Position': random.choice(['', 'Front', 'Rear', 'Left', 'Right']) if 'position' not in notes.lower() else ''
        })

        # Add some duplicates (about 5%)
        if random.random() < 0.05:
            applications.append(applications[-1].copy())

    # Create Applications DataFrame
    applications_df = pd.DataFrame(applications)

    # Add some completely invalid rows
    invalid_rows = [
        {'Part Number': '', 'Description': 'Missing Part Number', 'Year': '2020', 'Make': 'FORD', 'Model': 'F-150', 'Engine': '5.0L V8', 'Notes': '', 'Quantity': 1, 'Position': ''},
        {'Part Number': 'TEST-001', 'Description': 'Invalid Year', 'Year': '1850', 'Make': 'FORD', 'Model': 'F-150', 'Engine': '5.0L V8', 'Notes': '', 'Quantity': 1, 'Position': ''},
        {'Part Number': 'TEST-002', 'Description': 'Future Year', 'Year': '2050', 'Make': 'TOYOTA', 'Model': 'Camry', 'Engine': '2.5L I4', 'Notes': '', 'Quantity': 1, 'Position': ''},
        {'Part Number': 'TEST-003', 'Description': 'Unknown Make', 'Year': '2020', 'Make': 'UNKNOWN_MAKE', 'Model': 'Unknown', 'Engine': '', 'Notes': '', 'Quantity': 1, 'Position': ''},
    ]
    applications_df = pd.concat([applications_df, pd.DataFrame(invalid_rows)], ignore_index=True)

    # Create Products sheet
    unique_parts = applications_df[['Part Number', 'Description']].drop_duplicates()
    products_df = unique_parts.copy()
    products_df['Brand'] = 'TecAuto'
    products_df['MSRP'] = np.random.uniform(15, 250, len(products_df)).round(2)
    products_df['Weight_lbs'] = np.random.uniform(0.5, 25, len(products_df)).round(2)
    products_df['UPC'] = [f"0123456{i:05d}" for i in range(len(products_df))]

    # Create Pricing sheet
    pricing_df = products_df[['Part Number']].copy()
    pricing_df['List Price'] = np.random.uniform(20, 300, len(pricing_df)).round(2)
    pricing_df['Jobber Price'] = (pricing_df['List Price'] * 0.7).round(2)
    pricing_df['WD Price'] = (pricing_df['List Price'] * 0.5).round(2)

    # Create Images sheet
    images_df = products_df[['Part Number']].copy()
    images_df['Image URL'] = images_df['Part Number'].apply(lambda x: f"https://images.tecauto.com/{x}.jpg")
    images_df['Image Type'] = 'Primary'

    # Write to Excel with multiple sheets
    with pd.ExcelWriter(output_path, engine='openpyxl') as writer:
        applications_df.to_excel(writer, sheet_name='Applications', index=False)
        products_df.to_excel(writer, sheet_name='Products', index=False)
        pricing_df.to_excel(writer, sheet_name='Pricing', index=False)
        images_df.to_excel(writer, sheet_name='Images', index=False)

    print(f"Generated: {output_path}")
    print(f"  - Applications: {len(applications_df)} rows")
    print(f"  - Products: {len(products_df)} rows")
    print(f"  - Pricing: {len(pricing_df)} rows")
    print(f"  - Images: {len(images_df)} rows")

    return output_path


def generate_validation_report(output_path: str, num_errors: int = 300):
    """
    Generate a sample validation report (simulating PIM output).
    """
    print(f"Generating validation report with {num_errors} errors...")

    issue_types = [
        ('INVALID_BASEVEHICLE', 'HIGH', 'BaseVehicle ID not found in VCdb'),
        ('DUPLICATE_APPLICATION', 'HIGH', 'Duplicate application detected'),
        ('OVERLAPPING_APPLICATION', 'MEDIUM', 'Overlapping vehicle coverage'),
        ('MISSING_QUALIFIER', 'MEDIUM', 'Qualifier needed to differentiate'),
        ('INVALID_QUALIFIER', 'MEDIUM', 'Qualifier not found in Qdb'),
        ('INVALID_PART_TYPE', 'LOW', 'Part type could not be mapped'),
        ('MISSING_REQUIRED_FIELD', 'CRITICAL', 'Required field is empty'),
    ]

    # Weight toward certain error types
    weights = [0.25, 0.20, 0.15, 0.15, 0.10, 0.10, 0.05]

    errors = []
    for i in range(num_errors):
        issue_type, severity, desc_template = random.choices(issue_types, weights=weights)[0]

        part_num = f"{random.choice(['BP', 'BR', 'OF', 'AF', 'SA'])}-{random.randint(1001, 1500)}"
        basevid = random.randint(100000, 200000)
        year = random.randint(2010, 2024)
        make = random.choice(['CHEVROLET', 'FORD', 'TOYOTA', 'HONDA', 'GMC'])
        model = random.choice(['Silverado', 'F-150', 'Camry', 'Civic', 'Sierra'])

        errors.append({
            'Error ID': i + 1,
            'Part Number': part_num,
            'Issue Type': issue_type,
            'Severity': severity,
            'Description': desc_template,
            'BaseVehicleID': basevid,
            'Year': year,
            'Make': make,
            'Model': model,
            'Row Number': random.randint(2, 4200)
        })

    errors_df = pd.DataFrame(errors)

    # Sort by severity
    severity_order = {'CRITICAL': 0, 'HIGH': 1, 'MEDIUM': 2, 'LOW': 3}
    errors_df['_sort'] = errors_df['Severity'].map(severity_order)
    errors_df = errors_df.sort_values('_sort').drop(columns=['_sort'])

    errors_df.to_excel(output_path, index=False)

    print(f"Generated: {output_path}")
    print(f"  - Total errors: {len(errors_df)}")
    print(f"  - By severity: {errors_df['Severity'].value_counts().to_dict()}")

    return output_path


def generate_vcdb_reference(output_path: str):
    """
    Generate a sample VCdb reference file.
    """
    print("Generating VCdb reference data...")

    vehicles = []
    basevid = 100000

    # Common vehicles
    vehicle_configs = [
        ('CHEVROLET', 'Silverado 1500', range(2000, 2025)),
        ('CHEVROLET', 'Silverado 2500 HD', range(2000, 2025)),
        ('CHEVROLET', 'Colorado', range(2004, 2025)),
        ('CHEVROLET', 'Tahoe', range(1995, 2025)),
        ('FORD', 'F-150', range(1975, 2025)),
        ('FORD', 'F-250 Super Duty', range(1999, 2025)),
        ('FORD', 'Mustang', range(1964, 2025)),
        ('FORD', 'Explorer', range(1991, 2025)),
        ('TOYOTA', 'Camry', range(1983, 2025)),
        ('TOYOTA', 'Corolla', range(1968, 2025)),
        ('TOYOTA', 'RAV4', range(1996, 2025)),
        ('TOYOTA', 'Tacoma', range(1995, 2025)),
        ('HONDA', 'Accord', range(1976, 2025)),
        ('HONDA', 'Civic', range(1973, 2025)),
        ('HONDA', 'CR-V', range(1997, 2025)),
        ('RAM', '1500', range(2011, 2025)),
        ('RAM', '2500', range(2011, 2025)),
        ('GMC', 'Sierra 1500', range(1999, 2025)),
        ('GMC', 'Sierra 2500 HD', range(2001, 2025)),
        ('JEEP', 'Wrangler', range(1987, 2025)),
        ('JEEP', 'Grand Cherokee', range(1993, 2025)),
        ('NISSAN', 'Altima', range(1993, 2025)),
        ('NISSAN', 'Rogue', range(2008, 2025)),
    ]

    make_ids = {}
    model_ids = {}

    for make, model, years in vehicle_configs:
        if make not in make_ids:
            make_ids[make] = len(make_ids) + 1
        if (make, model) not in model_ids:
            model_ids[(make, model)] = len(model_ids) + 1

        for year in years:
            vehicles.append({
                'BaseVehicleID': basevid,
                'Year': year,
                'MakeID': make_ids[make],
                'Make': make,
                'ModelID': model_ids[(make, model)],
                'Model': model
            })
            basevid += 1

    vcdb_df = pd.DataFrame(vehicles)
    vcdb_df.to_excel(output_path, index=False)

    print(f"Generated: {output_path}")
    print(f"  - Total vehicles: {len(vcdb_df)}")

    return output_path


def main():
    """Generate all sample data files."""
    output_dir = Path(__file__).parent

    # Create the sample files
    generate_customer_catalog(
        output_dir / 'Catalog_2024_FINAL_v3_NEW.xlsx',
        num_rows=4200
    )

    generate_validation_report(
        output_dir / 'Assessment_Report.xlsx',
        num_errors=300
    )

    generate_vcdb_reference(
        output_dir / 'VCdb_Reference.xlsx'
    )

    print("\n" + "=" * 60)
    print("Sample data generation complete!")
    print("=" * 60)


if __name__ == '__main__':
    main()
