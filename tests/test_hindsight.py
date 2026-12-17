from services.hindsight_service import (
    reflect_on_experiences
)

def main():
    print("TRADEMIND REFLECT TEST")

    question = (
        "What previous simulated trading experience "
        "involved following a predefined risk rule? "
        "Explain only what the stored memories support."
    )

    try:
        print("\nAsking Hindsight to reflect...")
        
        answer = reflect_on_experiences(question)

        print("\nHINDSIGHT REFLECTION:")
        print(answer)

        print("\nREFLECT test completed.")

    except Exception as error:
        print("\nREFLECT test failed:")
        print(type(error).__name__, str(error))


if __name__ == "__main__":
    main()
