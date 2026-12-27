# Architecture
Browser → FastAPI (`app.py`) → Genie (`agent.py`) → MCP tools → `core.py` → SQLite and JSON data.
External MCP clients call the same tools at `/mcp`.

- Rules live in `core.py`, so REST, MCP and Genie share them.
- Confirmation id: random, per user, expires in 5 minutes, single use, tied to the exact cart. A prompt cannot bypass it.
- Genie's model has no `place_order`; code places the order only when the user replies yes. Above Rs 2000 it needs a second yes. External MCP clients must send `confirm_high_value`.
- Restaurant descriptions are never returned by any tool, which removes that injection path.
- Order status is simulated from elapsed time.
