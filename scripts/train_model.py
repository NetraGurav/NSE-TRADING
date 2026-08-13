import sys
from pathlib import Path

# Add project root to Python module search path
project_root = str(Path(__file__).resolve().parent.parent)
if project_root not in sys.path:
    sys.path.insert(0, project_root)

import os
import pandas as pd
from config.settings import get_logger
from ml.trainer import ModelTrainer
from scripts.generate_replay_data import generate_dataset

logger = get_logger("TrainModelScript")

def main():
    dataset_path = "data/replay_ticks_dataset.csv"
    if not Path(dataset_path).exists():
        logger.info("Dataset CSV not found. Generating new dataset...")
        df = generate_dataset()
    else:
        logger.info(f"Loading existing dataset from {dataset_path}...")
        df = pd.read_csv(dataset_path)

    trainer = ModelTrainer(model_dir="data/models")
    report = trainer.train_and_evaluate(df, data_source_label="Synthetic Replay Dataset")

    # Format model evaluation report
    report_text = f"""====================================================================
NSE AI/ML SMMA CROSSOVER MODEL EVALUATION REPORT
====================================================================
Data Source: {report['data_source']}
Train Samples: {report['train_samples']} | Test Samples: {report['test_samples']}

MODEL PERFORMANCE METRICS:
--------------------------------------------------------------------
Precision:           {report['precision']:.4f}
Recall:              {report['recall']:.4f}
F1-Score:            {report['f1_score']:.4f}

Confusion Matrix (Actual vs Predicted):
  TN: {report['confusion_matrix'][0][0]} | FP: {report['confusion_matrix'][0][1]}
  FN: {report['confusion_matrix'][1][0]} | TP: {report['confusion_matrix'][1][1]}

SIMULATED TRADING PERFORMANCE COMPARISON:
--------------------------------------------------------------------
Total Test Crossovers:            {report['total_test_trades']}
ML-Accepted Crossovers:           {report['ml_accepted_trades']}
Baseline P/L ("Trade All"):        Rs. {report['baseline_pnl']:+,.2f}
ML-Filtered P/L ("Trade Accept"):  Rs. {report['ml_filtered_pnl']:+,.2f}
P/L Net Improvement:              {report['pnl_improvement_pct']:+,.2f}%
====================================================================
"""
    print(report_text)

    report_file = Path("data/model_report.txt")
    report_file.parent.mkdir(parents=True, exist_ok=True)
    report_file.write_text(report_text, encoding="utf-8")
    logger.info(f"Model report saved to {report_file}")

if __name__ == "__main__":
    main()
