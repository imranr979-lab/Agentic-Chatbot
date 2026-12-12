# Tools

All tools are registered in `middleware.py` and bound to the model. The system prompt tells Claude when to use each one.

| Tool | Purpose | Service | Key |
|---|---|---|---|
| `search_tool` (TavilySearch) | Current events and web answers, 5 results, advanced depth | Tavily | `TAVILY_API_KEY` |
| `calculator` | Math expressions with `math`, `abs`, `round`, `min`, `max`, `sum` | local | none |
| `get_stock_price` | Latest quote by ticker (Alpha Vantage `GLOBAL_QUOTE`) | Alpha Vantage | see Troubleshooting |
| `get_current_weather` | Geocodes the city, then fetches current conditions in metric units | OpenWeather | `OPENWEATHER_API_KEY` |
| `rag_tool` | Retrieves the top 4 chunks from the uploaded PDF | FAISS + Voyage | `VOYAGE_API_KEY` |
| `purchase_stock` | Simulated order that pauses for human approval | local | none |

## Weather output
Condition, temperature, feels-like, humidity, pressure, wind speed and visibility. Errors are returned as readable messages (missing key, invalid key, timeout, location not found).

## System prompt rules (summary)
Use `rag_tool` for PDF questions and never invent document content; use search for current information; use the calculator for math; use the stock tool for prices; use `purchase_stock` to buy; use the weather tool for current weather; otherwise answer directly.

## Adding a tool
1. Write a function with the `@tool` decorator and a clear docstring (the model reads it).
2. Add it to the `tools` list in `middleware.py`; it is bound and added to the `ToolNode` automatically.
3. Mention when to use it in the system prompt inside `chat_node`.
