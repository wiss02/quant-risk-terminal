"""FastAPI server and dark-mode interactive dashboard for Quant Risk Terminal."""

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

from app.engine import SPECS, calculate_position_size, run_backtest

app = FastAPI(title="Quant Risk Terminal", version="1.0.0")


class BacktestInput(BaseModel):
    symbol: str = "XAUUSD"
    bars: int = Field(default=450, ge=100, le=3000)
    seed: int = Field(default=42, ge=1, le=99999)
    initial_capital: float = Field(default=10000.0, gt=100.0)
    risk_pct: float = Field(default=1.0, gt=0.05, le=10.0)
    fast_period: int = Field(default=20, ge=5, le=100)
    slow_period: int = Field(default=50, ge=15, le=250)


class PositionSizeInput(BaseModel):
    symbol: str = "XAUUSD"
    balance: float = Field(default=10000.0, gt=10.0)
    risk_pct: float = Field(default=1.0, gt=0.05, le=20.0)
    entry: float = Field(..., gt=0.0)
    stop_loss: float = Field(..., gt=0.0)


@app.get("/api/health")
def health():
    return {"status": "ok", "symbols": list(SPECS.keys())}


@app.post("/api/backtest")
def api_backtest(payload: BacktestInput):
    try:
        return run_backtest(
            symbol=payload.symbol,
            bars=payload.bars,
            seed=payload.seed,
            initial_capital=payload.initial_capital,
            risk_pct=payload.risk_pct,
            fast_period=payload.fast_period,
            slow_period=payload.slow_period,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/risk/position-size")
def api_position_size(payload: PositionSizeInput):
    try:
        spec = SPECS.get(payload.symbol.upper(), SPECS["XAUUSD"])
        return calculate_position_size(
            balance=payload.balance,
            risk_pct=payload.risk_pct,
            entry=payload.entry,
            stop_loss=payload.stop_loss,
            contract_size=spec["contract"],
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


DASHBOARD_HTML = """<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="UTF-8">
<title>Quant Risk Terminal</title>
<style>
  body { background:#080c14; color:#e5edf8; font-family:system-ui,sans-serif; margin:0; padding:20px; }
  .header { display:flex; justify-content:space-between; align-items:center; border-bottom:1px solid #23314d; padding-bottom:12px; margin-bottom:18px; }
  .grid { display:grid; grid-template-columns:300px 1fr; gap:18px; }
  .card { background:#101726; border:1px solid #23314d; border-radius:10px; padding:16px; margin-bottom:14px; }
  .kpis { display:grid; grid-template-columns:repeat(4,1fr); gap:12px; margin-bottom:14px; }
  .kpi strong { display:block; font-size:1.3rem; font-family:monospace; margin-top:4px; }
  label { display:block; font-size:0.8rem; color:#8fa1bd; margin-bottom:10px; }
  input, select { width:100%; box-sizing:border-box; background:#162033; color:#fff; border:1px solid #23314d; padding:7px; border-radius:6px; margin-top:4px; }
  button { width:100%; background:#f59e0b; color:#080c14; border:none; padding:10px; font-weight:700; border-radius:6px; cursor:pointer; }
  canvas { width:100%; background:#0c1220; border-radius:8px; }
</style>
</head>
<body>
<div class="header">
  <h2>QUANT RISK TERMINAL · ECN Engine</h2>
  <a href="/docs" style="color:#f59e0b;">Swagger API Docs</a>
</div>
<div class="grid">
  <div class="card">
    <label>Instrumento
      <select id="symbol"><option>XAUUSD</option><option>BTCUSD</option><option>EURUSD</option></select>
    </label>
    <label>Capital Inicial (USD)<input id="cap" type="number" value="10000"></label>
    <label>Riesgo por Trade (%)<input id="risk" type="number" step="0.1" value="1.0"></label>
    <label>EMA Rápida<input id="fast" type="number" value="20"></label>
    <label>EMA Lenta<input id="slow" type="number" value="50"></label>
    <button onclick="runSim()">Ejecutar Backtest ECN</button>
  </div>
  <div>
    <div class="kpis">
      <div class="card kpi">Equidad Final<strong id="k-eq">$0</strong></div>
      <div class="card kpi">Sharpe Ratio<strong id="k-sh">0.00</strong></div>
      <div class="card kpi">Max Drawdown<strong id="k-dd" style="color:#ef4444;">0%</strong></div>
      <div class="card kpi">Profit Factor<strong id="k-pf">0.00</strong></div>
    </div>
    <div class="card">
      <h3>Curva de Capital (Mark-to-Market)</h3>
      <canvas id="chart" width="800" height="260"></canvas>
    </div>
  </div>
</div>
<script>
async function runSim() {
  const body = {
    symbol: document.getElementById("symbol").value,
    initial_capital: Number(document.getElementById("cap").value),
    risk_pct: Number(document.getElementById("risk").value),
    fast_period: Number(document.getElementById("fast").value),
    slow_period: Number(document.getElementById("slow").value)
  };
  const res = await fetch("/api/backtest", {method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify(body)});
  const data = await res.json();
  const m = data.metrics;
  document.getElementById("k-eq").textContent = "$" + m.final_equity.toFixed(2);
  document.getElementById("k-sh").textContent = m.sharpe_ratio.toFixed(2);
  document.getElementById("k-dd").textContent = "-" + m.max_drawdown_pct.toFixed(2) + "%";
  document.getElementById("k-pf").textContent = m.profit_factor.toFixed(2);
  const c = document.getElementById("chart"), ctx = c.getContext("2d"), eq = data.equity_curve;
  ctx.clearRect(0, 0, c.width, c.height);
  const minV = Math.min(...eq), maxV = Math.max(...eq) || 1;
  ctx.beginPath(); ctx.strokeStyle = "#10b981"; ctx.lineWidth = 2;
  eq.forEach((v, i) => {
    const x = (i / (eq.length - 1)) * c.width;
    const y = c.height - ((v - minV) / (maxV - minV || 1)) * (c.height - 20) - 10;
    i === 0 ? ctx.moveTo(x, y) : ctx.lineTo(x, y);
  });
  ctx.stroke();
}
runSim();
</script>
</body>
</html>"""


@app.get("/", response_class=HTMLResponse)
def dashboard():
    return DASHBOARD_HTML
