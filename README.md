# Quant Risk Terminal

Motor cuantitativo orientado a eventos para **backtesting bajo condiciones ECN reales**, auditoría institucional de riesgo (*Drawdown*, *Sharpe*, *Sortino*, *VaR/CVaR*) y dimensionamiento óptimo de posición (*ECN Lot Sizing* + *Half-Kelly*), construido con **Python**, **FastAPI** y un panel interactivo en **HTML5 Canvas**.

## Arquitectura y Módulos

- `app/engine/indicators.py` — Indicadores vectorizados (EMA, SMA, ATR Wilder, RSI, Volatilidad).
- `app/engine/risk_metrics.py` — Ratios institucionales (Sharpe, Sortino, Calmar, Max Drawdown, VaR/CVaR 95%, Half-Kelly).
- `app/engine/generator.py` — Simulador OHLCV con clustering de volatilidad e importador CSV para MetaTrader 5 y TradingView.
- `app/engine/backtester.py` — Ejecución barra a barra sin sesgo de anticipación con spread, comisión y Trailing Stop ATR.
- `app/main.py` y `app/static/` — API REST con FastAPI y terminal web en modo oscuro.
- `tests/`, `Dockerfile` y `.github/workflows/ci.yml` — Pruebas automatizadas e integración continua.

## Ejecución Rápida

```bash
pip install -r requirements.txt
pytest -v
uvicorn app.main:app --reload --port 8000
```

O mediante contenedor Docker:

```bash
docker compose up --build -d
```

Desarrollado por **Wilson René Chura Quispe** (`@wiss02`) — Ingeniería de Sistemas.
