# Troubleshooting

## Problems and fixes
| Symptom | Cause | Fix |
|---|---|---|
| `ModuleNotFoundError` or install fails | Wrong Python or missing venv | Use Python 3.11 in a fresh virtual environment |
| PDF questions fail or say no index | No PDF uploaded yet, or `VOYAGE_API_KEY` missing | Attach a PDF first; set `VOYAGE_API_KEY` |
| "Weather API key is missing / invalid" | Key not set or not yet active | Set `OPENWEATHER_API_KEY`; new keys can take a while to activate |
| Search returns nothing | `TAVILY_API_KEY` missing | Set the key |
| Approve / Reject does not appear | Run did not reach `interrupt()` | Ask clearly to buy a stock with a symbol and quantity |
| Conversations gone after deploy | SQLite file is inside the container | Mount a volume for `chatbot.db` and `faiss_db` |
| Deploy fails with "X is missing" | A required GitHub secret is empty | Add the secret (including `VOYAGE_API_KEY`) |
| `ruff check .` fails in CI | Lint errors (rules E, F, I) | Run `ruff check . --fix` locally |
| Page not reachable on EC2 | Port 8501 closed | Open inbound TCP 8501 in the security group |

## Code issues to fix before sharing the project publicly
1. **Hard-coded API key.** `get_stock_price` in `middleware.py` has an Alpha Vantage key written in the URL. Anyone who reads the repo can use it, and it stays in git history. **Revoke the key, create a new one and read it from an environment variable** (for example `ALPHAVANTAGE_API_KEY`) using `requests.get(url, params={...})`. Add the variable to your secrets and to the workflow.
2. **`eval` in the calculator.** `eval(expression, {"__builtins__": {}}, ...)` reduces risk but is not a safe sandbox. Replace it with a small expression parser (for example the `ast` module with an allow-list of operations, or a library such as `simpleeval`).
3. **Dockerfile typo.** `python -m pip install --upgrade pio` should be `pip`. As written, the image build fails. The line above it also ends with a stray `\` inside a comment; remove it.
4. **Generated files in git.** Add `chatbot.db`, `faiss_db/` and `.DS_Store` to `.gitignore` and `.dockerignore`, and remove the `.idea/` folder from the repo.
5. **Secrets table.** `VOYAGE_API_KEY` is required by the deploy job; include it in the README secret list.
