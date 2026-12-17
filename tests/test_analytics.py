from services.analytics import get_analytics, get_equity_curve


def main():
    print("TRADEMIND ANALYTICS TEST")

    analytics = get_analytics()

    print("\nPERFORMANCE ANALYTICS:")
    for key, value in analytics.items():
        print(f"{key}: {value}")

    print("\nEQUITY CURVE:")
    print(get_equity_curve())

    print("\nSUCCESS: Analytics module is working.")


if __name__ == "__main__":
    main()
