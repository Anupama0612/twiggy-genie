"""FastAPI: REST commerce API, MCP server at /mcp, Genie chat."""
import json, sqlite3, contextlib, contextvars
from typing import TypedDict
from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import JSONResponse, StreamingResponse, FileResponse
from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings
import core, agent

USER = contextvars.ContextVar("user")
mcp = FastMCP("twiggy", stateless_http=True, transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False))
class Dish(TypedDict):
    dish_id: str; name: str; restaurant_id: str; restaurant: str; price: int; veg_type: str; spice_level: int; allergens: list[str]; rating: float; eta_minutes: int
class Menu(TypedDict): restaurant: str; is_open: bool; dishes: list[Dish]
class Line(TypedDict): dish_id: str; name: str; restaurant: str; quantity: int; price: int; line_total: int
class Cart(TypedDict): items: list[Line]; total: int
class Preview(Cart): confirmation_id: str; eta_minutes: int; address: str; over_budget: bool; needs_high_value_confirmation: bool
class Order(TypedDict): order_id: str; status: str; total: int; eta_minutes: int

@mcp.tool()
def search_restaurants(query: str = "", cuisine: str = "", veg_only: bool = False, max_price: int = 0, min_rating: float = 0, max_eta: int = 0, min_spice: int = 0, max_spice: int = 5, exclude_allergens: list[str] = [], restaurant: str = "") -> list[Dish]:
    """Find safe dishes from open restaurants in the user's city. query matches dish names; 0 means no limit. restaurant is an exact name or id."""
    return core.search(USER.get(), query, cuisine, veg_only, max_price, min_rating, max_eta, min_spice, max_spice, exclude_allergens, restaurant)
@mcp.tool()
def get_menu(restaurant_id: str) -> Menu:
    """Menu filtered to the user's diet and allergens."""
    return core.menu(USER.get(), restaurant_id)
@mcp.tool()
def add_to_cart(dish_id: str, quantity: int = 1) -> Cart:
    """Set the quantity of a dish in the cart. 0 removes it."""
    return core.add(USER.get(), dish_id, quantity)
@mcp.tool()
def view_cart() -> Cart:
    """Show the cart."""
    return core.cart(USER.get())
@mcp.tool()
def preview_order(max_total: int = 0) -> Preview:
    """Preview the cart and get a confirmation id. Pass max_total if the user gave a limit. Show this to the user and wait for yes."""
    return core.preview(USER.get(), max_total)
@mcp.tool()
def place_order(confirmation_id: str, confirm_high_value: bool = False) -> Order:
    """Order after the user says yes. Above Rs 2000 ask a second time, then set confirm_high_value."""
    return core.place(USER.get(), confirmation_id, confirm_high_value)
@mcp.tool()
def track_order(order_id: str) -> Order:
    """Order status."""
    return core.track(USER.get(), order_id)
@mcp.tool()
def cancel_order(order_id: str) -> Order:
    """Cancel before preparation starts."""
    return core.cancel(USER.get(), order_id)

mcp_app = mcp.streamable_http_app()
@contextlib.asynccontextmanager
async def lifespan(_):
    async with mcp.session_manager.run(): yield
app = FastAPI(lifespan=lifespan)

@app.middleware("http")
async def auth(req: Request, call_next):
    path = req.url.path
    if path == "/mcp" or (path.startswith("/api/") and path not in ("/api/signup", "/api/login", "/api/eval/token")):
        uid = core.user_for(req.headers.get("authorization", "").removeprefix("Bearer "))
        if not uid: return JSONResponse({"error": "invalid token"}, 401)
        USER.set(uid)
    return await call_next(req)
@app.exception_handler(ValueError)
async def bad(_, e): return JSONResponse({"error": str(e)}, 400)

@app.post("/api/eval/token")
def eval_token(p: dict): return {"token": core.issue_token(core.create_user(p))}
@app.post("/api/signup")
def signup(b: dict):
    if not b.get("email") or len(b.get("password", "")) < 8: raise HTTPException(400, "email and 8+ character password required")
    try: uid = core.create_user(b, b["email"].lower(), b["password"])
    except sqlite3.IntegrityError: raise HTTPException(409, "email already registered")
    return {"token": core.issue_token(uid)}
@app.post("/api/login")
def login(b: dict): return {"token": core.issue_token(core.login(b.get("email", "").lower(), b.get("password", "")))}
@app.get("/api/profile")
def get_profile(): return core.profile(USER.get())
@app.get("/api/search")
def api_search(query: str = "", cuisine: str = "", veg_only: bool = False, max_price: int = 0, min_rating: float = 0, max_eta: int = 0):
    return core.search(USER.get(), query, cuisine, veg_only, max_price, min_rating, max_eta)
@app.get("/api/restaurants/{rid}/menu")
def api_menu(rid: str): return core.menu(USER.get(), rid)
@app.get("/api/cart")
def api_cart(): return core.cart(USER.get())
@app.post("/api/cart")
def api_add(b: dict): return core.add(USER.get(), b.get("dish_id"), int(b.get("quantity", 1)))
@app.post("/api/orders/preview")
def api_preview(): return core.preview(USER.get())
@app.post("/api/orders")
def api_place(b: dict): return core.place(USER.get(), b.get("confirmation_id"), bool(b.get("confirm_high_value")))
@app.get("/api/orders/{oid}")
def api_track(oid: str): return core.track(USER.get(), oid)
@app.delete("/api/orders/{oid}")
def api_cancel(oid: str): return core.cancel(USER.get(), oid)

@app.post("/api/chat")
async def chat(b: dict):
    uid = USER.get()
    async def stream():
        USER.set(uid)
        try:
            async for event in agent.run(mcp, uid, str(b.get("message", ""))): yield json.dumps(event) + "\n"
        except Exception as e: yield json.dumps({"type": "reply", "text": f"Something failed: {e}"}) + "\n"
    return StreamingResponse(stream(), media_type="application/x-ndjson")
@app.get("/")
def home(): return FileResponse("index.html")
app.mount("/", mcp_app)
