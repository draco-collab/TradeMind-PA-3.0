# TradeMind PA 3.0

### It remembers your decisions. Learns from your experiences. Challenges your recurring mistakes.

**TradeMind PA 3.0** is an AI-powered simulated trading journal assistant that uses persistent AI memory to understand previous trading experiences, retrieve historical decisions, identify behavioural patterns and generate evidence-backed reflections.

Unlike traditional trading journals that simply store trade records, TradeMind transforms historical experiences into meaningful learning insights.

---

## 1. Problem Statement

Traditional trading journals have several limitations:

- They store trade information without deeply understanding its context.
- Users may repeatedly make similar behavioural mistakes.
- Manually reviewing historical decisions is time-consuming.
- Important lessons from previous experiences are easily forgotten.
- Basic performance statistics cannot fully explain decision-making behaviour.

There is a need for an intelligent journal that can remember previous experiences and help users learn from them.

## 2. Our Solution

TradeMind PA 3.0 combines structured simulated trading journals, AI reasoning and persistent memory to create an intelligent behavioural learning assistant.

It helps users:

- Record simulated trading experiences.
- Retrieve previous decisions using natural language.
- Understand recurring behavioural mistakes.
- Analyse strategies and decision-making.
- Receive contextual AI-generated reflections.
- Learn from previous experiences through persistent memory.

## 3. Core Features

### 3.1 Intelligent Dashboard

- Simulated trading performance overview.
- Total trades and win/loss statistics.
- Simulated profit and loss.
- Win-rate analysis.
- Interactive equity curve.
- Strategy performance visualisation.
- Market overview.

### 3.2 Simulated Trading Journal

- Record simulated trading experiences.
- Capture entry and exit prices.
- Support fractional quantities.
- Record trading strategies.
- Track mindset and emotional context.
- Document risk-rule adherence.
- Store experience notes.
- Synchronise journal experiences with Hindsight memory.

### 3.3 AI Behavioural Assistant

- Ask general educational questions.
- Ask questions about previous simulated experiences.
- Retrieve relevant historical memories.
- Generate contextual behavioural insights.
- Separate recorded evidence from AI interpretation.
- Gemini-powered primary AI responses.
- Ollama local text-generation fallback.

### 3.4 Memory Intelligence Centre

- Persistent memory using Hindsight.
- RETAIN, RECALL and REFLECT workflow.
- Historical memory retrieval.
- Evidence-linked reflections.
- Behavioural observations.
- Supporting source documents.
- Memory provenance and timeline.

### 3.5 AI Decision Review

- Pre-trade simulated decision review.
- Completed-trade analysis.
- Chart screenshot upload.
- Risk/reward calculations.
- Setup strengths and weaknesses.
- Risk-evidence assessment.
- Lessons learned.
- Pre-commitment rules.

---

## 4. Technology Stack

| Technology | Purpose |
|---|---|
| Python | Core application development |
| Streamlit | Interactive user interface |
| Pandas | Data processing and analytics |
| Plotly | Interactive charts |
| Google Gemini API | AI reasoning and supported multimodal analysis |
| Ollama | Local text-generation fallback |
| Hindsight Cloud | Persistent AI memory |
| CSV | Local simulated journal storage |

---

## 5. Hindsight Memory Architecture

Hindsight is the core intelligence layer of TradeMind PA 3.0.

It enables the application to remember, retrieve and reflect on previous simulated trading experiences.

### RETAIN — Store Experiences

When a simulated experience is recorded, relevant information is stored as persistent memory.

### RECALL — Retrieve Experiences

When a user asks about previous decisions, relevant historical memories are retrieved with their supporting source information.

### REFLECT — Learn from Experiences

Retrieved experiences are synthesised into contextual observations and behavioural reflections.

### Evidence-Based Intelligence

TradeMind distinguishes between:

- Recorded historical evidence.
- Retrieved memory facts.
- AI-generated interpretations.

This separation improves transparency and helps prevent AI-generated observations from being presented as verified historical facts.

Importantly, multiple retrieved facts do not necessarily represent multiple independent experiences.

---

## 6. System Architecture

```text
                 TRADEMIND PA 3.0
                         |
              Streamlit Application
                         |
       +-----------------+-----------------+
       |                 |                 |
   Dashboard        Trading Journal    AI Assistant
       |                 |                 |
       +-----------------+-----------------+
                         |
                   Service Layer
                         |
       +-----------------+-----------------+
       |                 |                 |
   Analytics        Gemini Service    Data Service
       |                 |                 |
       |            Ollama Fallback         |
       |                                   |
       +---------- Hindsight Service ------+
                         |
                  Hindsight Cloud
               RETAIN / RECALL / REFLECT
                         |
                   CSV Storage
```

---

## 7. Project Structure

```text
TradeMind_PA_3.0/
│
├── app.py
├── requirements.txt
├── README.md
├── .env.example
├── .gitignore
│
├── components/
│   ├── dashboard.py
│   ├── journal.py
│   ├── assistant.py
│   ├── memory_centre.py
│   ├── decision_review.py
│   ├── market_chart.py
│   └── theme.py
│
├── services/
│   ├── analytics.py
│   ├── data_service.py
│   ├── gemini_service.py
│   ├── hindsight_service.py
│   ├── assistant_logic.py
│   └── ollama_service.py
│
├── data/
│   └── sample_data.csv
│
└── tests/
```

---

## 8. Installation and Setup

### Prerequisites

- Python 3.12 or a compatible supported version.
- Git.
- Gemini API access.
- Hindsight Cloud configuration.
- Ollama for optional local fallback.

### Step 1: Clone the Repository

```bash
git clone YOUR_GITHUB_REPOSITORY_URL
cd TradeMind_PA_3.0
```

### Step 2: Create a Virtual Environment

```bash
python -m venv .venv
```

### Step 3: Activate the Environment

Windows PowerShell:

```powershell
.\.venv\Scripts\Activate.ps1
```

### Step 4: Install Dependencies

```bash
pip install -r requirements.txt
```

### Step 5: Configure Environment Variables

Create a `.env` file using `.env.example` as a reference.

Configure the required Gemini and Hindsight credentials.

**Never upload your actual `.env` file or expose API keys publicly.**

### Step 6: Run the Application

```bash
python -m streamlit run app.py
```

Open the local URL displayed in the terminal.

---

## 9. AI Processing Workflow

TradeMind handles different types of questions using contextual AI processing.

| Question Type | Application Behaviour |
|---|---|
| General Educational | Generates an educational explanation |
| Personal Historical | Retrieves relevant Hindsight memories |
| Mixed | Combines historical evidence with educational interpretation |

Gemini is used as the configured primary AI provider.

Ollama provides a local text-generation fallback when configured and available.

Chart vision analysis requires a supported multimodal provider.

---

## 10. Key Innovations

1. Persistent behavioural memory instead of static journal entries.
2. Evidence-grounded AI reflections.
3. Historical decision retrieval using natural language.
4. Separation of recorded facts from AI-generated interpretation.
5. Behavioural learning through repeated experiences.
6. Simulated pre-trade decision analysis.
7. Risk-evidence safeguards against unsupported compliance claims.

---

## 11. Testing and Reliability

TradeMind includes automated tests covering:

- CSV validation and persistence.
- Analytics calculations.
- Hindsight service operations.
- AI Assistant behaviour.
- Evidence provenance.
- Decision Review logic.
- Cache invalidation.
- Error handling.
- Streamlit application rendering.

Final regression and browser-verification results should be added after the latest implementation is verified.

---

## 12. Limitations

- TradeMind is an educational simulated trading journal.
- It does not execute live trades.
- AI-generated interpretations may not always be correct.
- Behavioural observations depend on the quality and quantity of recorded experiences.
- Numerical risk compliance requires sufficient account-equity and monetary-risk information.
- Gemini availability depends on provider access and quotas.
- The configured Ollama fallback is text-only.

---

## 13. Future Scope

- Improved behavioural pattern visualisation.
- More detailed memory evolution timelines.
- Expanded evidence-based reflections.
- Additional local AI model support.
- Improved reporting and export capabilities.
- More extensive automated UI testing.

---

## 14. Acknowledgements

We acknowledge the technologies and platforms that support this project:

- **Hindsight** — Persistent AI memory.
- **Google Gemini** — AI-powered reasoning and multimodal analysis.
- **Ollama** — Local AI model support.
- **Streamlit** — Interactive application development.
- **Python** — Core development and open-source ecosystem.

---

# TradeMind PA 3.0

### Remember every decision. Learn from every experience.