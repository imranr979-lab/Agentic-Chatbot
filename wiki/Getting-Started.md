# Getting Started

## Prerequisites
- Python 3.11
- API keys: Anthropic (required), Tavily, OpenWeather, Voyage AI (for PDF Q&A), optionally LangSmith

## Install
```bash
git clone https://github.com/imranr979-lab/Agentic-Chatbot.git
cd Agentic-Chatbot
python -m venv .venv
.venv\Scripts\activate            # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
```

## Configure
Create `.env` in the project root (see [Configuration](Configuration)):
```env
ANTHROPIC_API_KEY=...
TAVILY_API_KEY=...
OPENWEATHER_API_KEY=...
VOYAGE_API_KEY=...
```

## Run
```bash
streamlit run app.py
```
Open http://localhost:8501. The first message creates `chatbot.db` next to the app.

## Try these prompts
| Prompt | What happens |
|---|---|
| What is the weather in Dhaka? | `get_current_weather` |
| Latest news about LangGraph | Tavily search |
| Calculate sqrt(144) * 12 | `calculator` |
| Price of AAPL | `get_stock_price` |
| Buy 5 shares of TSLA | Graph pauses, Approve / Reject appears |
| Attach a PDF, then ask about it | `rag_tool` |

## Run with Docker
```bash
docker build -t agentic-chatbot .
docker run -p 8501:8501 --env-file .env agentic-chatbot
```
Note the Dockerfile typo described in [Troubleshooting](Troubleshooting) before building.
