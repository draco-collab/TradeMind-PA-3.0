from pathlib import Path
import pandas as pd
from datetime import datetime

# Project data folder
DATA_DIR = Path(__file__).resolve().parent.parent / "data"
DATA_FILE = DATA_DIR / "sample_data.csv"

COLUMNS = [
    "date",
    "symbol",
    "trade_type",
    "entry_price",
    "exit_price",
    "quantity",
    "profit_loss",
    "strategy",
    "risk_rule",
    "notes"
]


def load_trades():
    """Load saved simulated trading journal entries."""

    DATA_DIR.mkdir(parents=True, exist_ok=True)

    if not DATA_FILE.exists() or DATA_FILE.stat().st_size == 0:
        return pd.DataFrame(columns=COLUMNS)

    try:
        df = pd.read_csv(DATA_FILE)
    except pd.errors.EmptyDataError:
        return pd.DataFrame(columns=COLUMNS)

    for column in COLUMNS:
        if column not in df.columns:
            df[column] = None

    return df[COLUMNS]



def save_trade(trade):
    """Save a simulated trade to the CSV journal."""

    DATA_DIR.mkdir(parents=True, exist_ok=True)

    required_fields = [
        "symbol",
        "trade_type",
        "entry_price",
        "exit_price",
        "quantity"
    ]

    for field in required_fields:
        if field not in trade or trade[field] in (None, ""):
            raise ValueError(f"Missing required field: {field}")

    entry = float(trade["entry_price"])
    exit_price = float(trade["exit_price"])
    quantity = int(trade["quantity"])

    if entry <= 0 or exit_price <= 0 or quantity <= 0:
        raise ValueError("Prices and quantity must be positive.")

    trade_type = str(trade["trade_type"]).strip().lower()

    if trade_type not in ("buy", "sell"):
        raise ValueError("Trade type must be buy or sell.")

    if trade_type == "buy":
        profit_loss = (exit_price - entry) * quantity
    else:
        profit_loss = (entry - exit_price) * quantity

    new_trade = {
        "date": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "symbol": str(trade["symbol"]).strip().upper(),
        "trade_type": trade_type,
        "entry_price": entry,
        "exit_price": exit_price,
        "quantity": quantity,
        "profit_loss": round(profit_loss, 2),
        "strategy": trade.get("strategy", ""),
        "risk_rule": trade.get("risk_rule", ""),
        "notes": trade.get("notes", "")
    }

    df = load_trades()
    df = pd.concat([df, pd.DataFrame([new_trade])], ignore_index=True)
    df.to_csv(DATA_FILE, index=False)

    return new_trade


def get_trade_statistics():
    """Calculate basic journal statistics."""

    df = load_trades()

    if df.empty:
        return {
            "total_trades": 0,
            "winning_trades": 0,
            "losing_trades": 0,
            "total_profit_loss": 0
        }

    pnl = pd.to_numeric(df["profit_loss"], errors="coerce").fillna(0)

    return {
        "total_trades": len(df),
        "winning_trades": int((pnl > 0).sum()),
        "losing_trades": int((pnl < 0).sum()),
        "total_profit_loss": round(float(pnl.sum()), 2)
    }
