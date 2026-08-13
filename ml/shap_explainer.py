import numpy as np
import pandas as pd
import shap
from typing import Dict, List, Any, Tuple
from config.settings import get_logger

logger = get_logger("SHAPExplainer")

FEATURE_DESCRIPTIONS = {
    "ltq_ratio_2m_5m": "LTQ volume surge ratio",
    "ltq_delta_2m_5m": "2-min vs 5-min LTQ delta",
    "surge_aligned": "Volume surge signal alignment",
    "bid_ask_imbalance": "Order book bid/ask depth imbalance",
    "spread_pct": "Bid-Ask spread percentage",
    "etq_trend_5_20": "5-min ETQ execution trend",
    "volatility_5m": "5-min LTP price volatility",
    "smma_dist_pct": "SMMA(20) vs SMMA(120) distance",
    "time_since_last_cross": "Duration since last crossover",
    "signal_type_code": "Signal direction flag"
}

class SHAPExplainer:
    """
    Tree-based SHAP Explainer generating deterministic plain-English explanations.
    Strictly NO LLMs or external orchestration frameworks.
    """
    def __init__(self, model: Any, feature_names: List[str]):
        self.model = model
        self.feature_names = feature_names
        self.explainer = None
        self._init_explainer()

    def _init_explainer(self):
        try:
            self.explainer = shap.TreeExplainer(self.model)
        except Exception as e:
            logger.warning(f"Fallback to generic SHAP explainer: {e}")
            try:
                self.explainer = shap.Explainer(self.model)
            except Exception as ex:
                logger.error(f"Failed to initialize SHAP explainer: {ex}")

    def explain_instance(self, feature_dict: Dict[str, float], prediction_class: str, confidence: float) -> str:
        """
        Calculates SHAP values for a single feature vector and formats natural language explanation.
        """
        # Convert dictionary to DataFrame matching training feature columns
        df_inst = pd.DataFrame([feature_dict])[self.feature_names]

        top_pos_feat = ""
        top_neg_feat = ""

        if self.explainer:
            try:
                shap_vals = self.explainer.shap_values(df_inst)
                if isinstance(shap_vals, list):
                    shap_arr = shap_vals[1][0] if len(shap_vals) > 1 else shap_vals[0][0]
                elif len(shap_vals.shape) == 3:
                    shap_arr = shap_vals[0, :, 1]
                else:
                    shap_arr = shap_vals[0]

                # Pair feature name, SHAP value, and actual feature value
                feat_impacts = list(zip(self.feature_names, shap_arr, df_inst.iloc[0].values))
                feat_impacts.sort(key=lambda x: abs(x[1]), reverse=True)

                pos_factors = [f for f in feat_impacts if f[1] > 0]
                neg_factors = [f for f in feat_impacts if f[1] < 0]

                if pos_factors:
                    f_name, f_shap, f_val = pos_factors[0]
                    desc = FEATURE_DESCRIPTIONS.get(f_name, f_name)
                    top_pos_feat = f"{desc} ({f_val:.2f})"
                
                if neg_factors:
                    f_name, f_shap, f_val = neg_factors[0]
                    desc = FEATURE_DESCRIPTIONS.get(f_name, f_name)
                    top_neg_feat = f"{desc} ({f_val:.2f})"

            except Exception as e:
                logger.error(f"SHAP explanation computation error: {e}")

        # Construct template explanation sentence
        ltq_ratio = feature_dict.get("ltq_ratio_2m_5m", 1.0)
        imbalance = feature_dict.get("bid_ask_imbalance", 0.0)

        if prediction_class == "ACCEPT":
            if top_pos_feat:
                explanation = f"ACCEPTED ({confidence:.0f}% conf): Supported by strong {top_pos_feat}. LTQ surge ratio {ltq_ratio:.2f}x confirms trade momentum."
            else:
                explanation = f"ACCEPTED ({confidence:.0f}% conf): High conviction crossover with favorable LTQ surge ratio ({ltq_ratio:.2f}x) and positive order flow imbalance ({imbalance:+.2f})."
        else:  # AVOID
            if top_neg_feat:
                explanation = f"AVOIDED ({confidence:.0f}% conf): High risk due to unfavorable {top_neg_feat}. Insufficient volume alignment to sustain move."
            else:
                explanation = f"AVOIDED ({confidence:.0f}% conf): Low conviction crossover; LTQ ratio ({ltq_ratio:.2f}x) and order book depth indicate potential false breakout."

        return explanation
