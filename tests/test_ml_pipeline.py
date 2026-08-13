import pytest
from datetime import datetime, timedelta
from data_layer.base_provider import TickData
from signals.crossover import CrossoverEvent
from ml.feature_engineering import FeatureExtractor
from ml.inference import CrossoverInferenceEngine

def test_feature_extraction():
    extractor = FeatureExtractor()
    now = datetime.now()

    # Add background ticks
    for i in range(10):
        t = TickData(
            symbol="INFY",
            ltp=150.0 + i,
            ltq=1000 * (i + 1),
            bid_price=149.9, bid_qty=500000,
            ask_price=150.1, ask_qty=400000,
            timestamp=now - timedelta(seconds=(10 - i) * 30)
        )
        extractor.add_tick(t)

    event = CrossoverEvent(
        signal_id="sig123",
        symbol="INFY",
        timestamp=now,
        signal_type="BUY",
        ltp=160.0,
        smma20=15.0,
        smma120=14.0,
        prev_smma20=13.5,
        prev_smma120=14.0
    )

    last_tick = TickData(
        symbol="INFY", ltp=160.0, ltq=8000,
        bid_price=159.9, bid_qty=600000,
        ask_price=160.1, ask_qty=400000,
        timestamp=now
    )

    feats = extractor.extract_features(event, last_tick, etq_5m=50000, etq_20m=150000, etq_60m=400000)
    
    assert "ltq_ratio_2m_5m" in feats
    assert "bid_ask_imbalance" in feats
    assert "spread_pct" in feats
    assert "volatility_5m" in feats
    assert feats["signal_type_code"] == 1.0

def test_inference_engine():
    engine = CrossoverInferenceEngine()
    dummy_feats = {
        "signal_type_code": 1.0,
        "ltq_ratio_2m_5m": 2.45,
        "ltq_delta_2m_5m": 1200.0,
        "surge_aligned": 1.0,
        "bid_ask_imbalance": 0.35,
        "spread_pct": 0.08,
        "etq_trend_5_20": 1.25,
        "volatility_5m": 0.45,
        "smma_dist_pct": 0.85,
        "time_since_last_cross": 1800.0
    }

    verdict, conf, explanation = engine.evaluate_crossover(dummy_feats)
    assert verdict in ["ACCEPT", "AVOID"]
    assert 0.0 <= conf <= 100.0
    assert len(explanation) > 10
    assert ("ACCEPTED" in explanation or "AVOIDED" in explanation)
