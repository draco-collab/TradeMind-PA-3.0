from services.data_service import (
    save_trade,
    load_trades,
    get_trade_statistics
)


def main():
    print("TRADEMIND DATA SERVICE TEST")

    trade = {
        "symbol": "DEMO",
        "trade_type": "buy",
        "entry_price": 100,
        "exit_price": 110,
        "quantity": 2,
        "strategy": "Test strategy",
        "risk_rule": "Predefined risk limit",
        "notes": "Sample simulated trade"
    }

    saved = save_trade(trade)

    print("\nSAVED TRADE:")
    print(saved)

    print("\nJOURNAL ENTRIES:")
    print(load_trades())

    print("\nSTATISTICS:")
    print(get_trade_statistics())

    print("\nSUCCESS: Data service is working.")


if __name__ == "__main__":
    main()
