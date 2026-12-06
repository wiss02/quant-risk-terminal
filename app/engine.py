"""Quantitative ECN backtesting, volatility indicators, and institutional risk metrics."""

from typing import Dict, List, Optional
import math
import random
from datetime import datetime, timedelta

SPECS: Dict[str, Dict[str, float]] = {
    "XAUUSD": {"price": 2650.0, "contract": 100.0, "spread": 0.18, "vol": 0.0032, "dec": 2},
    "BTCUSD": {"price": 96500.0, "contract": 1.0, "spread": 18.0, "vol": 0.0065, "dec": 2},
    "EURUSD": {"price": 1.0580, "contract": 100000.0, "spread": 0.00012, "vol": 0.0014, "dec": 5},
}


def ema(values: List[float], period: int) -> List[float]:
    n = len(values)
    out = [float("nan")] * n
    if n < period or period <= 0:
        return out
    alpha = 2.0 / (period + 1.0)
    prev = sum(values[:period]) / period
    out[period - 1] = prev
    for i in range(period, n):
        prev = (values[i] - prev) * alpha + prev
        out[i] = prev
    return out


def atr(highs: List[float], lows: List[float], closes: List[float], period: int = 14) -> List[float]:
    n = len(closes)
    out = [float("nan")] * n
    if n <= period:
        return out
    tr = [highs[0] - lows[0]] + [
        max(highs[i] - lows[i], abs(highs[i] - closes[i - 1]), abs(lows[i] - closes[i - 1]))
        for i in range(1, n)
    ]
    prev = sum(tr[1 : period + 1]) / period
    out[period] = prev
    for i in range(period + 1, n):
        prev = (prev * (period - 1) + tr[i]) / period
        out[i] = prev
    return out


def generate_ohlcv(symbol: str = "XAUUSD", bars: int = 400, seed: int = 42) -> List[Dict]:
    spec = SPECS.get(symbol.upper(), SPECS["XAUUSD"])
    rng = random.Random(seed)
    price = spec["price"]
    sigma = spec["vol"]
    base_vol = spec["vol"]
    dec = int(spec["dec"])
    start = datetime(2026, 6, 1)
    candles: List[Dict] = []

    for i in range(bars):
        drift = 0.00016 * (1.4 if (i // 60) % 2 == 0 else -0.7)
        shock = rng.gauss(0.0, 1.0)
        sigma = math.sqrt(0.12 * base_vol**2 + 0.18 * (sigma * shock) ** 2 + 0.70 * sigma**2)
        close_p = max(price * math.exp(drift + sigma * shock), price * 0.2)
        span = abs(price * sigma * rng.uniform(0.6, 1.5))
        high_p = max(price, close_p) + span * 0.6
        low_p = min(price, close_p) - span * 0.6
        candles.append({
            "timestamp": (start + timedelta(hours=i)).strftime("%Y-%m-%d %H:%M"),
            "open": round(price, dec),
            "high": round(high_p, dec),
            "low": round(low_p, dec),
            "close": round(close_p, dec),
        })
        price = close_p
    return candles


def calculate_position_size(
    balance: float,
    risk_pct: float,
    entry: float,
    stop_loss: float,
    contract_size: float = 100.0,
    win_rate_pct: float = 52.0,
    rr_ratio: float = 1.8,
) -> Dict[str, float]:
    dist = abs(entry - stop_loss)
    if balance <= 0 or dist <= 1e-9 or contract_size <= 0:
        raise ValueError("Invalid sizing parameters")
    risk_usd = balance * (risk_pct / 100.0)
    lots = max(0.01, math.floor((risk_usd / (dist * contract_size)) * 100.0) / 100.0)
    p = max(0.0, min(1.0, win_rate_pct / 100.0))
    half_kelly = max(0.0, (p - (1.0 - p) / rr_ratio) * 50.0) if rr_ratio > 0 else 0.0
    return {
        "recommended_lots": round(lots, 2),
        "risk_amount_usd": round(risk_usd, 2),
        "stop_distance": round(dist, 5),
        "half_kelly_pct": round(half_kelly, 2),
    }


def run_backtest(
    symbol: str = "XAUUSD",
    bars: int = 400,
    seed: int = 42,
    initial_capital: float = 10000.0,
    risk_pct: float = 1.0,
    fast_period: int = 20,
    slow_period: int = 50,
    atr_sl_mult: float = 2.0,
    atr_tp_mult: float = 3.2,
    commission_per_lot: float = 7.0,
) -> Dict:
    if fast_period >= slow_period:
        raise ValueError("fast_period must be smaller than slow_period")
    spec = SPECS.get(symbol.upper(), SPECS["XAUUSD"])
    candles = generate_ohlcv(symbol, bars=bars, seed=seed)
    closes = [c["close"] for c in candles]
    highs = [c["high"] for c in candles]
    lows = [c["low"] for c in candles]
    fast = ema(closes, fast_period)
    slow = ema(closes, slow_period)
    atr_v = atr(highs, lows, closes, 14)

    equity = initial_capital
    equity_curve: List[float] = []
    trades: List[Dict] = []
    pos: Optional[Dict] = None

    for i, bar in enumerate(candles):
        if pos is not None:
            side = pos["side"]
            exit_p = None
            if side == "LONG" and bar["low"] <= pos["sl"]:
                exit_p = pos["sl"]
            elif side == "LONG" and bar["high"] >= pos["tp"]:
                exit_p = pos["tp"]
            elif side == "SHORT" and bar["high"] >= pos["sl"]:
                exit_p = pos["sl"]
            elif side == "SHORT" and bar["low"] <= pos["tp"]:
                exit_p = pos["tp"]

            if exit_p is not None:
                sign = 1.0 if side == "LONG" else -1.0
                net = (exit_p - pos["entry"]) * sign * pos["lots"] * spec["contract"] - pos["lots"] * commission_per_lot
                equity += net
                trades.append({
                    "id": len(trades) + 1,
                    "side": side,
                    "entry_time": pos["time"],
                    "exit_time": bar["timestamp"],
                    "lots": pos["lots"],
                    "net_pnl": round(net, 2),
                })
                pos = None

        if pos is None and i > slow_period and not math.isnan(atr_v[i]) and atr_v[i] > 0:
            sig = None
            if fast[i - 1] <= slow[i - 1] and fast[i] > slow[i]:
                sig = "LONG"
            elif fast[i - 1] >= slow[i - 1] and fast[i] < slow[i]:
                sig = "SHORT"
            if sig:
                half_sp = spec["spread"] * 0.5
                entry_p = bar["close"] + half_sp if sig == "LONG" else bar["close"] - half_sp
                sl_p = entry_p - atr_v[i] * atr_sl_mult if sig == "LONG" else entry_p + atr_v[i] * atr_sl_mult
                tp_p = entry_p + atr_v[i] * atr_tp_mult if sig == "LONG" else entry_p - atr_v[i] * atr_tp_mult
                sz = calculate_position_size(equity, risk_pct, entry_p, sl_p, spec["contract"])
                pos = {"side": sig, "time": bar["timestamp"], "entry": entry_p, "sl": sl_p, "tp": tp_p, "lots": sz["recommended_lots"]}

        equity_curve.append(round(equity, 2))

    peak = equity_curve[0]
    dd_curve: List[float] = []
    max_dd = 0.0
    for eq in equity_curve:
        peak = max(peak, eq)
        dd = ((eq - peak) / peak) * 100.0 if peak > 0 else 0.0
        dd_curve.append(round(dd, 3))
        max_dd = max(max_dd, abs(dd))

    rets = [(equity_curve[i] - equity_curve[i - 1]) / equity_curve[i - 1] for i in range(1, len(equity_curve)) if equity_curve[i - 1] > 0]
    mean_r = sum(rets) / len(rets) if rets else 0.0
    std_r = math.sqrt(sum((r - mean_r) ** 2 for r in rets) / max(1, len(rets) - 1)) if len(rets) > 1 else 0.0
    sharpe = (mean_r / std_r) * math.sqrt(252 * 24) if std_r > 1e-12 else 0.0
    sorted_r = sorted(rets)
    var_95 = abs(sorted_r[max(0, int(0.05 * len(sorted_r)))]) * 100.0 if sorted_r else 0.0
    wins = [t["net_pnl"] for t in trades if t["net_pnl"] > 0]
    losses = [abs(t["net_pnl"]) for t in trades if t["net_pnl"] < 0]

    return {
        "symbol": symbol.upper(),
        "bars": bars,
        "metrics": {
            "final_equity": round(equity_curve[-1], 2),
            "net_profit": round(equity_curve[-1] - initial_capital, 2),
            "total_return_pct": round(((equity_curve[-1] - initial_capital) / initial_capital) * 100.0, 2),
            "sharpe_ratio": round(sharpe, 2),
            "max_drawdown_pct": round(max_dd, 2),
            "var_95_pct": round(var_95, 2),
            "total_trades": len(trades),
            "win_rate_pct": round((len(wins) / len(trades)) * 100.0, 1) if trades else 0.0,
            "profit_factor": round(sum(wins) / sum(losses), 2) if sum(losses) > 0 else 0.0,
        },
        "equity_curve": equity_curve,
        "drawdown_curve": dd_curve,
        "trades": trades,
    }
