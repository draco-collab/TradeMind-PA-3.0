# TradeMind PA 3.0

**AI-Powered Simulated Trading Journal Assistant**

> *Tagline: It remembers your decisions. Learns from your experiences. Challenges your recurring mistakes.*

## 1. Project Overview

TradeMind PA 3.0 is an AI-powered simulated trading journal assistant that uses persistent memory to transform past trading experiences into meaningful insights.

Unlike traditional trading journals that only store records, TradeMind uses Hindsight memory and Google Gemini to recall previous experiences, identify recurring behavioural patterns, and provide evidence-based reflections.

It helps users understand their previous decisions and learn from their recorded simulated trading experiences.

## 2. Problem Statement

Traditional trading journals mainly focus on recording entries, exits and profit or loss. They often lack the ability to remember previous experiences and connect them with current decisions.

As a result, users may repeat mistakes without recognising recurring patterns.

TradeMind addresses this problem through persistent AI memory and intelligent analysis.

## 3. Key Features

- **Smart Trading Journal:** Record simulated trades, strategies, risk rules and personal reflections.
- **Persistent AI Memory:** Store previous experiences using Hindsight Cloud.
- **AI Assistant:** Use Google Gemini to analyse questions with retrieved historical memories.
- **Behavioural Insights:** Review recurring decisions and identify patterns supported by recorded evidence.
- **Performance Dashboard:** View trade statistics, win rate and simulated profit/loss.
- **Analytics:** Examine strategy performance and cumulative simulated results.
- **Memory-Based Responses:** Retrieve relevant previous experiences to support AI-generated answers.

## 4. Technology Stack

| Technology | Purpose |
| :--- | :--- |
| Python | Core application logic |
| Streamlit | User interface |
| Hindsight Cloud | Persistent memory |
| Google Gemini | AI response generation |
| Pandas | Data processing and analytics |
| Plotly | Interactive visualisations |
| CSV | Journal data storage |

## 5. System Architecture

1. Users record simulated trading experiences through the Streamlit journal.
2. Trade information is saved in CSV storage.
3. The experience is sent to Hindsight for persistent memory.
4. Users ask questions through the AI Assistant.
5. Hindsight retrieves relevant memories.
6. Gemini analyses the question using the retrieved memory context.
7. The application displays the response and supporting memories.

## 6. Project Structure

```text
TradeMind_PA_3.0/
│
├── services/
│   ├── analytics.py
│   ├── data_service.py
│   ├── gemini_service.py
│   ├── hindsight_service.py
│   └── assistant_logic.py
│
├── components/
│   ├── dashboard.py
│   ├── journal.py
│   └── assistant.py
│
├── data/
│   └── sample_data.csv
│
├── tests/
│   ├── test_analytics.py
│   ├── test_assistant.py
│   ├── test_assistant_ui.py
│   ├── test_dashboard.py
│   ├── test_data_service.py
│   ├── test_gemini.py
│   ├── test_hindsight.py
│   ├── test_journal.py
│   └── test_journal_memory.py
│
├── app.py
├── requirements.txt
├── .env
├── .env.example
├── .gitignore
└── README.md
