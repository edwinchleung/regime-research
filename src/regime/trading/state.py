"""TradingState — persistent state across daily runs."""

import json
from pathlib import Path
from typing import Dict, List
from dataclasses import dataclass, field, asdict


@dataclass
class TradingState:
    """Persistent state across daily runs."""

    positions: Dict[str, float] = field(default_factory=dict)
    equity: float = 100000.0
    peak_equity: float = 100000.0
    cash: float = 100000.0
    daily_pnl: List[Dict] = field(default_factory=list)
    last_run: str = ""
    hmm_forward_states: Dict[str, List[float]] = field(default_factory=dict)
    total_trades: int = 0
    entry_prices: Dict[str, float] = field(default_factory=dict)
    shares: Dict[str, float] = field(default_factory=dict)

    def save(self, path: Path):
        with open(path, "w") as f:
            json.dump(asdict(self), f, indent=2, default=str)

    @classmethod
    def load(cls, path: Path) -> "TradingState":
        if not path.exists():
            return cls()
        with open(path) as f:
            data = json.load(f)
        return cls(**data)
