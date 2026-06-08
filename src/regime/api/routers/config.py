"""GET/POST /api/config — read and update MasterConfig."""

from fastapi import APIRouter
from regime.api.schemas import MasterConfigRequest

router = APIRouter(prefix="/api/config", tags=["config"])

_config_override: dict | None = None


def get_current_config_dict() -> dict:
    """Return current config as dict, with any overrides applied."""
    from regime.config import config_survivorship_adjusted
    base = config_survivorship_adjusted()
    result = {
        "data": {
            "asset_groups": [
                {
                    "name": g.name,
                    "tickers": g.tickers,
                    "start_date": g.start_date,
                    "end_date": g.end_date,
                    "benchmark": g.benchmark,
                }
                for g in base.data.asset_groups
            ],
            "freq": base.data.freq,
        },
        "hmm": {
            "n_states": base.hmm.n_states,
            "covariance_type": base.hmm.covariance_type,
            "n_iter": base.hmm.n_iter,
            "n_restarts": base.hmm.n_restarts,
            "confidence_threshold": base.hmm.confidence_threshold,
        },
        "walk_forward": {
            "train_window": base.walk_forward.train_window,
            "test_window": base.walk_forward.test_window,
            "embargo_days": base.walk_forward.embargo_days,
            "step_size": base.walk_forward.step_size,
            "min_train_samples": base.walk_forward.min_train_samples,
        },
        "evaluation": {
            "transaction_cost_bps": base.evaluation.transaction_cost_bps,
            "slippage_bps": base.evaluation.slippage_bps,
            "risk_free_rate": base.evaluation.risk_free_rate,
            "trading_days_per_year": base.evaluation.trading_days_per_year,
            "min_regime_duration": base.evaluation.min_regime_duration,
        },
    }
    if _config_override:
        for section, values in _config_override.items():
            if section in result and isinstance(values, dict):
                result[section].update(values)
    return result


@router.get("")
async def get_config():
    return get_current_config_dict()


@router.post("")
async def update_config(req: MasterConfigRequest):
    global _config_override
    _config_override = req.model_dump(exclude_unset=True)
    return get_current_config_dict()
