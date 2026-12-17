from services.assistant_logic import ask_trademind


def main():
    print("TRADEMIND AI INTEGRATION TEST")

    question = (
        "What previous simulated trading experiences "
        "do you remember about following risk rules?"
    )

    print("\nQuestion:", question)
    print("\nProcessing...")

    result = ask_trademind(question)

    if result["success"]:
        print("\nGEMINI RESPONSE:")
        print(result["answer"])

        print("\nRETRIEVED MEMORIES:")
        for memory in result["memories"]:
            print("-", memory["text"])

        print("\nSUCCESS: Hindsight and Gemini are integrated.")

    else:
        print("\nINTEGRATION FAILED:")
        print(result["answer"])
        print(result.get("error", "Unknown error"))


if __name__ == "__main__":
    main()
