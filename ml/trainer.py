import os
from pathlib import Path
import joblib
import numpy as np
import pandas as pd
from typing import Dict, Any, Tuple
from sklearn.metrics import classification_report, confusion_matrix, precision_score, recall_score, f1_score
from sklearn.preprocessing import StandardScaler
from xgboost import XGBClassifier
from config.settings import get_logger

logger = get_logger("MLTrainer")

FEATURE_COLUMNS = [
    "signal_type_code",
    "ltq_ratio_2m_5m",
    "ltq_delta_2m_5m",
    "surge_aligned",
    "bid_ask_imbalance",
    "spread_pct",
    "etq_trend_5_20",
    "volatility_5m",
    "smma_dist_pct",
    "time_since_last_cross"
]

class ModelTrainer:
    """
    Trains XGBoost/LightGBM model using time-series split and evaluates P/L gain.
    """
    def __init__(self, model_dir: str = "data/models"):
        self.model_dir = Path(model_dir)
        self.model_dir.mkdir(parents=True, exist_ok=True)
        self.scaler = StandardScaler()
        self.model = None

    def train_and_evaluate(self, df: pd.DataFrame, data_source_label: str = "Synthetic Replay Data") -> Dict[str, Any]:
        """
        Executes time-series train/val/test split, trains model, and outputs evaluation report.
        """
        if df.empty or len(df) < 10:
            raise ValueError(f"Insufficient data rows ({len(df)}) for model training.")

        # Ensure dataset is sorted by timestamp (time-series aware split)
        df_sorted = df.sort_values("timestamp").reset_index(drop=True)

        X = df_sorted[FEATURE_COLUMNS].copy()
        y = df_sorted["target_profitable"].values
        pnls = df_sorted["pnl"].values

        # Time-series Split: 70% Train, 15% Validation, 15% Test
        n = len(df_sorted)
        train_idx = int(n * 0.70)
        val_idx = int(n * 0.85)

        X_train, y_train = X.iloc[:train_idx], y[:train_idx]
        X_val, y_val = X.iloc[train_idx:val_idx], y[train_idx:val_idx]
        X_test, y_test, pnl_test = X.iloc[val_idx:], y[val_idx:], pnls[val_idx:]

        # Preprocessing: Fit scaler on training set ONLY (prevent data leakage)
        X_train_scaled = self.scaler.fit_transform(X_train)
        X_val_scaled = self.scaler.transform(X_val)
        X_test_scaled = self.scaler.transform(X_test)

        # Train XGBoost Classifier
        logger.info(f"Training XGBoost model on {len(X_train)} samples ({data_source_label})...")
        self.model = XGBClassifier(
            n_estimators=100,
            max_depth=4,
            learning_rate=0.05,
            subsample=0.8,
            colsample_bytree=0.8,
            random_state=42
        )
        self.model.fit(
            X_train_scaled, y_train,
            eval_set=[(X_val_scaled, y_val)],
            verbose=False
        )

        # Evaluate on Test Set
        y_pred = self.model.predict(X_test_scaled)
        y_prob = self.model.predict_proba(X_test_scaled)[:, 1]

        precision = precision_score(y_test, y_pred, zero_division=0)
        recall = recall_score(y_test, y_pred, zero_division=0)
        f1 = f1_score(y_test, y_pred, zero_division=0)
        conf_mat = confusion_matrix(y_test, y_pred).tolist()

        # P/L Comparison: Unfiltered Baseline vs ML-Filtered Strategy
        baseline_total_pnl = float(np.sum(pnl_test))
        # ML-Filtered: Only take trades where predicted label == 1 (ACCEPT)
        ml_accepted_mask = (y_pred == 1)
        ml_filtered_pnl = float(np.sum(pnl_test[ml_accepted_mask]))
        
        trades_total = len(y_test)
        trades_accepted = int(np.sum(ml_accepted_mask))

        report = {
            "data_source": data_source_label,
            "train_samples": len(X_train),
            "test_samples": len(X_test),
            "precision": float(precision),
            "recall": float(recall),
            "f1_score": float(f1),
            "confusion_matrix": conf_mat,
            "baseline_pnl": baseline_total_pnl,
            "ml_filtered_pnl": ml_filtered_pnl,
            "total_test_trades": trades_total,
            "ml_accepted_trades": trades_accepted,
            "pnl_improvement_pct": float(((ml_filtered_pnl - baseline_total_pnl) / (abs(baseline_total_pnl) + 1e-5)) * 100.0)
        }

        # Save model bundle to disk
        model_path = self.model_dir / "crossover_model.joblib"
        bundle = {
            "model": self.model,
            "scaler": self.scaler,
            "feature_names": FEATURE_COLUMNS,
            "report": report
        }
        joblib.dump(bundle, model_path)
        logger.info(f"Model successfully saved to {model_path}")

        return report
