from services.assistant_logic import save_trade_and_remember


def main():
    print("TRADEMIND JOURNAL + HINDSIGHT TEST")

    trade = {
        "symbol": "MEMORYTEST",
        "trade_type": "buy",
        "entry_price": 100,
        "exit_price": 115,
        "quantity": 2,
        "strategy": "Test strategy",
        "risk_rule": "Follow predefined risk limit",
        "notes": "Testing automatic memory storage"
    }

    result = save_trade_and_remember(trade)

    print("\nRESULT:")
    print(result)

    if result["success"]:
        print("\nSUCCESS: Trade saved and stored in Hindsight.")
    else:
        print("\nTEST FAILED:")
        print(result["message"])
        print(result.get("error", "Unknown error"))


if __name__ == "__main__":
    main()
