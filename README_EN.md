# Cross-Department Duplicate Medication Risk Detection

Analyzes inpatient/outpatient prescription流转日志 (prescription flow logs), detects duplicate medication risks for the same patient across different departments within a time window (ATC first 5 digits match), and outputs a risk prescription list for pharmacist review.

## Features

- **Data Import**: Supports CSV prescription data import with automatic Chinese/English header handling
- **ATC Code Mapping**: Built-in 50+ common drug ATC code mappings, supports fuzzy matching and custom extensions
- **Time Window Aggregation**: Aggregates all prescriptions within 7 days by patient ID, grouped by ATC code
- **Duplicate Medication Detection**: Detects prescription combinations with the same ATC code involving ≥2 different departments
- **Risk Level Assessment**: Calculates mild/moderate/severe risk based on overlap days and dose accumulation
- **CLI Tools**: Rich command-line tools supporting import, detection, query, statistics, and export
- **HTML Visualization Report**: Generates searchable/sortable risk prescription reports with charts

## Tech Stack

- Python 3
- SQLite (data storage)
- Rich (CLI beautification)
- Jinja2 (HTML templates)
- Chart.js (charts)

## Installation

```bash
pip install -r requirements.txt
```

## Usage Examples

```bash
# 1. Import prescription data
python cli.py import data/sample_prescriptions.csv

# 2. Run duplicate medication detection
python cli.py detect

# 3. View detection results
python cli.py list

# 4. Export HTML report
python cli.py export

# 5. View statistics summary
python cli.py stats

# 6. Query patient prescriptions
python cli.py query patient P001
```

## Configuration

The following parameters can be adjusted in `config.py`:

- `WINDOW_DAYS`: Time window in days (default 7)
- `ATC_MATCH_LEN`: ATC match length (default 5 digits)
- `DB_PATH`: Database path
- `RISK_OVERLAP_MILD`: Mild risk overlap days threshold (default >3 days)
- `RISK_OVERLAP_MODERATE`: Moderate risk overlap days threshold (default >5 days)
- `RISK_OVERLAP_SEVERE`: Severe risk overlap days threshold (default >7 days)
- `DEPARTMENT_COUNT_THRESHOLD`: Department count threshold (default ≥2 departments triggers detection)

Environment variables can also be used (see .env.example)

## Command Reference

| Command | Description |
|---------|-------------|
| `python cli.py import <csv>` | Import CSV prescription data |
| `python cli.py detect` | Run cross-department duplicate medication detection |
| `python cli.py detect --dry-run` | Dry run (don't save results) |
| `python cli.py list` | View detection results |
| `python cli.py list -l severe` | Show only severe risks |
| `python cli.py stats` | Display statistics summary |
| `python cli.py export` | Export HTML report |
| `python cli.py export-csv` | Export CSV format |
| `python cli.py atc list` | View ATC mapping table |
| `python cli.py atc search <keyword>` | Search ATC mappings |
| `python cli.py atc add --drug-code X --drug-name Y --atc-code Z` | Add ATC mapping |
| `python cli.py query patient <patient_id>` | Query patient prescriptions |
| `python cli.py query drug <drug_name>` | Query drug usage records |
| `python cli.py query department <department>` | Query department prescription summary |

## Project Structure

```
drug-interaction-sentinel/
├── .gitignore
├── README.md
├── buymeacoffee.png
├── requirements.txt
├── config.py
├── db_models.py
├── data_importer.py
├── atc_mapper.py
├── aggregation_engine.py
├── detection_engine.py
├── analytics.py
├── timeline.py
├── report_generator.py
├── cli.py
├── data/
│   ├── prescriptions.db
│   └── sample_prescriptions.csv
├── templates/
│   └── report_template.html
└── tests/
```

## Project Background

Cross-department duplicate medication is a significant risk point in hospital pharmacy management. When the same patient visits different departments, information may not be shared, leading to duplicate prescriptions and increased medication risks. This tool automatically detects cross-department duplicate medication risks by analyzing prescription flow logs, helping pharmacists quickly identify high-risk prescriptions requiring review.
