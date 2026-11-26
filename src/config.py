"""Central configuration: paths, random seeds and simulation sizes."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA_RAW = ROOT / "data" / "raw"
DATA_PROCESSED = ROOT / "data" / "processed"
SQL_DIR = ROOT / "sql"
OUTPUTS = ROOT / "outputs"
FIGURES = OUTPUTS / "figures"
TABLES = OUTPUTS / "tables"
SQL_RESULTS = OUTPUTS / "sql_results"
DB_PATH = DATA_PROCESSED / "monte_carlo.db"

# Fixed random seeds -> every run is exactly reproducible
MASTER_SEED = 42
SCENARIO_SEEDS = {"S1": 1001, "S2": 1002, "S3": 1003}
THEORY_SEED = 2024
SENSITIVITY_SEED = 7

# Simulation sizes (brief requires >= 10,000)
N_SIMULATIONS = 50_000
CONVERGENCE_SIZES = [100, 300, 1_000, 3_000, 10_000, 30_000, 100_000, 300_000]
CONVERGENCE_REPLICATIONS = 200
COVERAGE_REPLICATIONS = 2_000
COVERAGE_SAMPLE_SIZE = 1_000

CONFIDENCE = 0.95
VAR_LEVEL = 0.95
WORK_DAYS_PER_WEEK = 5

for p in (DATA_PROCESSED, FIGURES, TABLES, SQL_RESULTS):
    p.mkdir(parents=True, exist_ok=True)
