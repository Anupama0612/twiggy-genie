# Twiggy Genie
## Run
    pip install -r requirements.txt
    export LLM_API_KEY=your_key          # PowerShell: $env:LLM_API_KEY="your_key"
    uvicorn app:app --port 8000
## Test token
    curl -X POST localhost:8000/api/eval/token -H "Content-Type: application/json" -d '{"diet":"veg","allergens":["peanut"],"city":"Pune","budget":500}'
## MCP
Streamable HTTP at `/mcp`, header `Authorization: Bearer <token>`. Try `npx @modelcontextprotocol/inspector`.
## Tests and evals
    pytest
    python evals.py http://localhost:8000 40
## Eval results
_Paste the real output here._
## Limitations
Chat history is in memory. SQLite resets on redeploy without a persistent disk. Open/closed uses the `is_open` flag, not opening hours. Replies stream per step, not per token.
