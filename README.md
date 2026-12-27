# \# Twiggy Genie

# 

# Live app: https://twiggy-genie-4ixa.onrender.com

# 

# \## Run

# &#x20;   pip install -r requirements.txt

# &#x20;   export LLM\_API\_KEY=your\_key    # PowerShell: $env:LLM\_API\_KEY="your\_key"

# &#x20;   uvicorn app:app --port 8000

# 

# \## Test token

# &#x20;   curl -X POST https://twiggy-genie-4ixa.onrender.com/api/eval/token -H "Content-Type: application/json" -d '{"diet":"veg","allergens":\["peanut"],"city":"Pune","budget":500}'

# 

# \## MCP

# Streamable HTTP at `/mcp`, header `Authorization: Bearer <token>`.

# Try `npx @modelcontextprotocol/inspector`.

# 

# \## Tests and evals

# &#x20;   pytest

# &#x20;   python evals.py http://localhost:8000 25

# 

# \## Eval results

# Partial run: 22 of 25 intents, local server, openai/gpt-oss-20b (free tier).

# 

# \- Task success: 14/22 (64%)

# \- Constraint violations recorded: 0

# \- Failures: 8, including 1 timeout

# \- Average tool calls, latency, cost: not measured (run not completed)

# 

# Failure analysis: in an earlier run Genie asked questions on clear requests

# or ran out of tool steps. I tightened the prompt, returned "No matching

# dishes" for empty searches and made scoring stricter. Step-limit failures

# still occur (intent 2), and intent 4 picked a dish instead of asking.

# Some "nothing found" replies are scored as failures even where the dataset

# may have no match. The pass checks are heuristic.

# 

# \## Limitations

# Chat history is in memory. SQLite resets on redeploy without a persistent disk.

# Open/closed uses the `is\_open` flag, not opening hours.

# Replies stream per step, not per token.

