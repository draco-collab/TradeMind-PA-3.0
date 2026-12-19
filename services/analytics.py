import pandas as pd
from services.data_service import load_trades


def get_analytics():
    """Calculate performance analytics from journal entries."""

    df = load_trades()

    if df.empty:
        return {
            "total_trades": 0,
            "winning_trades": 0,
            "losing_trades": 0,
            "win_rate": 0.0,
            "total_profit_loss": 0.0,
            "average_profit_loss": 0.0,
            "best_trade": 0.0,
            "worst_trade": 0.0,
            "strategy_performance": {}
        }

    df["profit_loss"] = pd.to_numeric(
        df["profit_loss"], errors="coerce"
    ).fillna(0)

    pnl = df["profit_loss"]

    total = len(df)
    wins = int((pnl > 0).sum())
    losses = int((pnl < 0).sum())

    normalized_strategy = (
        df["strategy"]
        .fillna("")
        .astype(str)
        .str.strip()
        .replace("", "Unspecified")
    )
    strategy_performance = (
        df.assign(_normalized_strategy=normalized_strategy)
        .groupby("_normalized_strategy", sort=True)["profit_loss"]
        .sum()
        .round(2)
        .to_dict()
    )

    return {
        "total_trades": total,
        "winning_trades": wins,
        "losing_trades": losses,
        "win_rate": round((wins / total) * 100, 2),
        "total_profit_loss": round(float(pnl.sum()), 2),
        "average_profit_loss": round(float(pnl.mean()), 2),
        "best_trade": round(float(pnl.max()), 2),
        "worst_trade": round(float(pnl.min()), 2),
        "strategy_performance": strategy_performance
    }


def get_equity_curve():
    """Return cumulative simulated profit/loss over time."""

    df = load_trades()

    if df.empty:
        return pd.DataFrame(columns=["date", "profit_loss", "cumulative_pnl"])

    df["profit_loss"] = pd.to_numeric(
        df["profit_loss"], errors="coerce"
    ).fillna(0)

    df["date"] = pd.to_datetime(df["date"], errors="coerce")

    df = df.dropna(subset=["date"]).sort_values("date").copy()

    df["cumulative_pnl"] = df["profit_loss"].cumsum()

    return df[["date", "profit_loss", "cumulative_pnl"]]
