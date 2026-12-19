from datetime import datetime
import math
import os
from pathlib import Path
import tempfile

import numpy as np
import pandas as pd

# Project data folder
DATA_DIR = Path(__file__).resolve().parent.parent / "data"
DATA_FILE = DATA_DIR / "sample_data.csv"

REQUIRED_COLUMNS = (
    "date",
    "symbol",
    "trade_type",
    "entry_price",
    "exit_price",
    "quantity",
    "profit_loss",
)

REQUIRED_NUMERIC_COLUMNS = (
    "entry_price",
    "exit_price",
    "quantity",
    "profit_loss",
)

OPTIONAL_TEXT_COLUMNS = (
    "strategy",
    "risk_rule",
    "notes",
)

COLUMNS = list(REQUIRED_COLUMNS) + list(OPTIONAL_TEXT_COLUMNS)

_LAST_DATA_ERROR: str | None = None


class DataPersistenceError(RuntimeError):
    """Raised when reading or atomically writing CSV journal data fails."""


def get_last_data_error() -> str | None:
    """Return the most recent CSV storage read/write error message, if any."""
    return _LAST_DATA_ERROR


def _validate_trades_df(df: pd.DataFrame) -> tuple[pd.DataFrame, str | None]:
    """
    Validate journal CSV headers, required text values, and numeric columns so malformed
    files are rejected cleanly instead of synthesizing phantom trades.
    """
    raw_headers = [str(col) for col in df.columns]
    cleaned_headers = [col.strip() for col in raw_headers]
    if any(not col or col.startswith("Unnamed:") for col in cleaned_headers):
        return (
            pd.DataFrame(columns=COLUMNS),
            "Malformed CSV journal header: empty or unnamed column detected.",
        )
    if len(set(cleaned_headers)) != len(cleaned_headers):
        return (
            pd.DataFrame(columns=COLUMNS),
            "Malformed CSV journal header: duplicate column names detected.",
        )

    df = df.copy()
    df.columns = cleaned_headers

    missing_required = [col for col in REQUIRED_COLUMNS if col not in df.columns]
    if missing_required:
        return (
            pd.DataFrame(columns=COLUMNS),
            f"Malformed CSV journal schema: missing required column(s): {', '.join(missing_required)}.",
        )

    if df.empty:
        for opt_col in OPTIONAL_TEXT_COLUMNS:
            if opt_col not in df.columns:
                df[opt_col] = pd.Series(dtype="object")
        return df[COLUMNS], None

    for opt_col in OPTIONAL_TEXT_COLUMNS:
        if opt_col not in df.columns:
            df[opt_col] = ""

    for text_col in ("date", "symbol", "trade_type"):
        series = df[text_col]
        if series.isna().any() or (series.astype(str).str.strip() == "").any():
            return (
                pd.DataFrame(columns=COLUMNS),
                f"Malformed CSV journal row: missing value in required column '{text_col}'.",
            )

    normalized_sides = df["trade_type"].astype(str).str.strip().str.lower()
    if not normalized_sides.isin(["buy", "sell"]).all():
        return (
            pd.DataFrame(columns=COLUMNS),
            "Malformed CSV journal row: 'trade_type' values must be 'buy' or 'sell'.",
        )
    df["trade_type"] = normalized_sides

    invalid_numeric_cols: list[str] = []
    for num_col in REQUIRED_NUMERIC_COLUMNS:
        raw_series = df[num_col]
        if pd.api.types.is_bool_dtype(raw_series) or raw_series.apply(lambda v: isinstance(v, bool)).any():
            invalid_numeric_cols.append(num_col)
            continue
        parsed = pd.to_numeric(raw_series, errors="coerce")
        if parsed.isna().any() or not np.isfinite(parsed.to_numpy(dtype=float)).all():
            invalid_numeric_cols.append(num_col)
            continue
        if num_col in ("entry_price", "exit_price", "quantity") and (parsed <= 0).any():
            invalid_numeric_cols.append(num_col)
            continue
        if num_col == "quantity" and (parsed % 1 == 0).all():
            df[num_col] = parsed.astype("int64")
        else:
            df[num_col] = parsed.astype(float)

    if invalid_numeric_cols:
        return (
            pd.DataFrame(columns=COLUMNS),
            f"Malformed CSV journal row: invalid numeric value(s) in column(s): {', '.join(invalid_numeric_cols)}.",
        )

    return df[COLUMNS], None


def _read_trades_df(*, strict: bool = False) -> pd.DataFrame:
    """Read journal CSV safely; in strict mode, abort rather than risking data overwrite."""
    global _LAST_DATA_ERROR
    import csv

    DATA_DIR.mkdir(parents=True, exist_ok=True)

    if not DATA_FILE.exists() or DATA_FILE.stat().st_size == 0:
        _LAST_DATA_ERROR = None
        return pd.DataFrame(columns=COLUMNS)

    try:
        with DATA_FILE.open("r", encoding="utf-8-sig", newline="") as handle:
            header_row = next(csv.reader(handle), None)
    except (UnicodeDecodeError, csv.Error, OSError) as exc:
        _LAST_DATA_ERROR = f"Could not read CSV journal header safely: {exc}"
        if strict:
            raise DataPersistenceError(_LAST_DATA_ERROR) from exc
        return pd.DataFrame(columns=COLUMNS)

    if header_row is not None:
        cleaned_raw_headers = [str(col).strip() for col in header_row]
        if len(set(cleaned_raw_headers)) != len(cleaned_raw_headers):
            _LAST_DATA_ERROR = "Malformed CSV journal header: duplicate column names detected."
            if strict:
                raise DataPersistenceError(_LAST_DATA_ERROR)
            return pd.DataFrame(columns=COLUMNS)

    try:
        df = pd.read_csv(DATA_FILE)
    except pd.errors.EmptyDataError:
        _LAST_DATA_ERROR = None
        return pd.DataFrame(columns=COLUMNS)
    except (pd.errors.ParserError, UnicodeDecodeError, OSError) as exc:
        err_msg = f"Unable to read CSV journal storage ({type(exc).__name__}): {exc}"
        _LAST_DATA_ERROR = err_msg
        if strict:
            raise DataPersistenceError(
                "Existing CSV journal file could not be read cleanly; save aborted to preserve existing records."
            ) from exc
        return pd.DataFrame(columns=COLUMNS)

    validated_df, schema_err = _validate_trades_df(df)
    if schema_err:
        _LAST_DATA_ERROR = schema_err
        if strict:
            raise DataPersistenceError(
                f"{schema_err} Save aborted to preserve existing records."
            )
        return pd.DataFrame(columns=COLUMNS)

    _LAST_DATA_ERROR = None
    return validated_df


def load_trades():
    """Load saved simulated trading journal entries."""
    return _read_trades_df(strict=False)



def _parse_positive_float(value, field_label: str) -> float:
    """Parse a positive finite float value, rejecting booleans and invalid numbers."""
    if isinstance(value, bool):
        raise ValueError(f"{field_label} must be a positive number.")
    try:
        parsed = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{field_label} must be a valid number.") from exc
    if not math.isfinite(parsed) or parsed <= 0:
        raise ValueError("Prices and quantity must be positive.")
    return parsed


def _normalize_quantity(raw_quantity) -> int | float:
    """Parse positive integer or fractional quantity while preserving integer backward compatibility."""
    qty = _parse_positive_float(raw_quantity, "Quantity")
    rounded = round(qty, 4)
    normalized = rounded if rounded > 0 else qty
    if float(normalized).is_integer():
        return int(normalized)
    return float(normalized)


def _clean_optional_text(value) -> str:
    """Strip surrounding whitespace from optional text fields without stringifying None."""
    if value is None:
        return ""
    return str(value).strip()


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

    entry = _parse_positive_float(trade["entry_price"], "Entry price")
    exit_price = _parse_positive_float(trade["exit_price"], "Exit price")
    quantity = _normalize_quantity(trade["quantity"])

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
        "strategy": _clean_optional_text(trade.get("strategy")),
        "risk_rule": _clean_optional_text(trade.get("risk_rule")),
        "notes": _clean_optional_text(trade.get("notes")),
    }

    global _LAST_DATA_ERROR
    df = _read_trades_df(strict=True)
    new_row_df = pd.DataFrame([new_trade], columns=COLUMNS)
    out_df = new_row_df if df.empty else pd.concat([df, new_row_df], ignore_index=True)

    tmp_path: str | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            newline="",
            dir=DATA_DIR,
            prefix=".trademind_journal_",
            suffix=".tmp",
            delete=False,
        ) as tmp_file:
            tmp_path = tmp_file.name
        out_df.to_csv(tmp_path, index=False)
        os.replace(tmp_path, DATA_FILE)
        tmp_path = None
        _LAST_DATA_ERROR = None
    except OSError as exc:
        _LAST_DATA_ERROR = f"Unable to save trade to CSV journal ({type(exc).__name__}): {exc}"
        raise DataPersistenceError(
            "Unable to write trade to CSV journal storage. Existing saved trades were preserved."
        ) from exc
    finally:
        if tmp_path and os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except OSError:
                pass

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
