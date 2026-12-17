from services.hindsight_service import (
    recall_experiences,
    retain_experience
)
from services.gemini_service import generate_response
from services.data_service import save_trade


def ask_trademind(question):
    """Retrieve memories and generate an evidence-based response."""

    if not question or not question.strip():
        return {
            "success": False,
            "answer": "Please enter a question.",
            "memories": []
        }

    try:
        print("STEP 1: Connecting to Hindsight...")
        memories = recall_experiences(question)
        print("STEP 2: Hindsight recall completed.")

        

        memory_texts = [
            memory["text"]
            for memory in memories
            if memory.get("text")
        ]

        print("STEP 3: Sending request to Gemini...")

        answer = generate_response(
            question=question,
            memories=memory_texts
        )

        print("STEP 4: Gemini response received.")


        return {
            "success": True,
            "answer": answer,
            "memories": memories
        }

    except Exception as error:
        return {
            "success": False,
            "answer": (
                "Unable to process your request. "
                "Please check the AI services and try again."
            ),
            "memories": [],
            "error": type(error).__name__
        }


def save_trade_and_remember(trade):
    """
    Save a simulated trade and store its experience in Hindsight.
    """

    try:
        # Step 1: Save trade in CSV
        saved_trade = save_trade(trade)

        # Step 2: Prepare experience for persistent memory
        experience = (
            f"Simulated trading journal entry. "
            f"Date: {saved_trade['date']}. "
            f"Symbol: {saved_trade['symbol']}. "
            f"Trade type: {saved_trade['trade_type']}. "
            f"Entry price: {saved_trade['entry_price']}. "
            f"Exit price: {saved_trade['exit_price']}. "
            f"Quantity: {saved_trade['quantity']}. "
            f"Profit or loss: {saved_trade['profit_loss']}. "
            f"Strategy: {saved_trade['strategy']}. "
            f"Risk rule: {saved_trade['risk_rule']}. "
            f"Notes: {saved_trade['notes']}."
        )

        # Step 3: Store experience in Hindsight
        memory_result = retain_experience(
            experience=experience,
            context="TradeMind simulated trading journal"
        )

        return {
            "success": True,
            "saved": True,
            "memory_saved": True,
            "trade": saved_trade,
            "message": "Trade saved and remembered successfully."
        }

        
        
    except Exception as error:
        import traceback
        traceback.print_exc()

        return {
            "success": False,
            "answer": "Unable to process your request .Please check the terminal.",
            "memories": [],
            "error": type(error).__name__
        }


