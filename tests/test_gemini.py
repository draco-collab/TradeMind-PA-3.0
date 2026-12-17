from services.gemini_service import generate_response

def main():
    print("Testing TradeMind Gemini connection...")

    try:
        answer = generate_response(
            "Why is recording a decision before a simulated trade useful?"
        )

        print("\nGemini response:")
        print(answer)
        print("\nGEMINI CONNECTION SUCCESSFUL!")

    except Exception as error:
        print("\nGemini test failed:")
        print(type(error).__name__, str(error))


if __name__ == "__main__":
    main()
