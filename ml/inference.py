import os
import time
import concurrent.futures
from pathlib import Path
import joblib
import pandas as pd
import numpy as np
from typing import Dict, Tuple, Optional
from config.settings import get_logger
from ml.trainer import FEATURE_COLUMNS
from ml.shap_explainer import SHAPExplainer

logger = get_logger("InferenceEngine")

# Hard cap on model load time (seconds). If joblib.load + SHAP init exceed
# this, we fall back to the rule-based engine rather than hanging the startup.
_MODEL_LOAD_TIMEOUT_S: float = 10.0

class CrossoverInferenceEngine:
    """
    Real-time inference engine that evaluates SMMA crossovers and generates SHAP explanations.
    """
    def __init__(self, model_path: str = "data/models/crossover_model.joblib"):
        self.model_path = Path(model_path)
        self.model = None
        self.scaler = None
        self.feature_names = FEATURE_COLUMNS
        self.shap_explainer = None
        self.data_source_type = "Synthetic/Replay"
        self._load_model()

    def _load_model(self):
        if self.model_path is None or not Path(self.model_path).exists():
            logger.info("No trained model found — using rule-based inference fallback.")
            return

        t0 = time.perf_counter()
        logger.info(f"Loading ML model from {self.model_path} (timeout={_MODEL_LOAD_TIMEOUT_S}s)…")

        def _do_load():
            bundle = joblib.load(self.model_path)
            return bundle

        # ── joblib.load with timeout ───────────────────────────────────
        with concurrent.futures.ThreadPoolExecutor(max_workers=1, thread_name_prefix="JobLibLoad") as ex:
            future = ex.submit(_do_load)
            try:
                bundle = future.result(timeout=_MODEL_LOAD_TIMEOUT_S)
            except concurrent.futures.TimeoutError:
                logger.warning(
                    f"joblib.load timed out after {_MODEL_LOAD_TIMEOUT_S}s — "
                    "skipping model, falling back to rule-based engine."
                )
                return
            except Exception as e:
                logger.error(f"Error loading model from {self.model_path}: {e}")
                return

        elapsed_load = time.perf_counter() - t0
        logger.info(f"joblib.load complete in {elapsed_load:.3f}s")

        try:
            self.model = bundle["model"]
            self.scaler = bundle["scaler"]
            self.feature_names = bundle.get("feature_names", FEATURE_COLUMNS)
            report = bundle.get("report", {})
            self.data_source_type = report.get("data_source", "Synthetic/Replay")
        except Exception as e:
            logger.error(f"Model bundle is malformed: {e}")
            return

        # ── SHAP explainer init with timeout ───────────────────────────
        t_shap = time.perf_counter()
        logger.info("Initialising SHAP TreeExplainer…")

        def _init_shap():
            return SHAPExplainer(self.model, self.feature_names)

        with concurrent.futures.ThreadPoolExecutor(max_workers=1, thread_name_prefix="SHAPInit") as ex:
            future = ex.submit(_init_shap)
            try:
                self.shap_explainer = future.result(timeout=_MODEL_LOAD_TIMEOUT_S)
                logger.info(
                    f"SHAP explainer ready in {time.perf_counter() - t_shap:.3f}s | "
                    f"Total model init: {time.perf_counter() - t0:.3f}s | "
                    f"Source: {self.data_source_type}"
                )
            except concurrent.futures.TimeoutError:
                logger.warning(
                    f"SHAP TreeExplainer init timed out after {_MODEL_LOAD_TIMEOUT_S}s — "
                    "SHAP explanations disabled, rule-based fallback active."
                )
                self.shap_explainer = None
            except Exception as e:
                logger.error(f"SHAP explainer init error: {e}")
                self.shap_explainer = None

    def evaluate_crossover(self, feature_dict: Dict[str, float]) -> Tuple[str, float, str]:
        """
        Evaluates a feature vector and returns (verdict, confidence_pct, explanation_text).
        Verdict: "ACCEPT" or "AVOID"
        """
        # If model is loaded, run ML prediction + SHAP explanation
        if self.model and self.scaler:
            try:
                df_feat = pd.DataFrame([feature_dict])[self.feature_names]
                X_scaled = self.scaler.transform(df_feat)
                
                prob_profitable = float(self.model.predict_proba(X_scaled)[0, 1])
                verdict = "ACCEPT" if prob_profitable >= 0.50 else "AVOID"
                confidence = prob_profitable * 100.0 if verdict == "ACCEPT" else (1.0 - prob_profitable) * 100.0

                explanation = self.shap_explainer.explain_instance(
                    feature_dict=feature_dict,
                    prediction_class=verdict,
                    confidence=confidence
                )
                return verdict, round(confidence, 1), explanation
            except Exception as e:
                logger.error(f"Inference error: {e}")

        # Fallback Rule-Based Engine (if model file does not exist yet)
        ltq_ratio = feature_dict.get("ltq_ratio_2m_5m", 1.0)
        imbalance = feature_dict.get("bid_ask_imbalance", 0.0)
        spread_pct = feature_dict.get("spread_pct", 0.05)

        is_accept = (ltq_ratio >= 1.15) and (imbalance >= -0.10) and (spread_pct <= 0.25)
        verdict = "ACCEPT" if is_accept else "AVOID"
        confidence = 75.0 if is_accept else 68.0

        if is_accept:
            explanation = f"ACCEPTED ({confidence:.0f}% conf): Rule heuristic detected strong 2-min LTQ volume surge ({ltq_ratio:.2f}x) matching signal direction."
        else:
            explanation = f"AVOIDED ({confidence:.0f}% conf): Rule heuristic flagged low LTQ volume ratio ({ltq_ratio:.2f}x) and potential slippage risk."

        return verdict, round(confidence, 1), explanation
