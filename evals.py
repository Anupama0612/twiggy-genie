"""Runs the sample intents against a running server: python evals.py http://localhost:8000 40"""
import sys, json, time, os, httpx
import core
base, n = sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 25
rows = []
for it in json.load(open("data/intents.json"))[:n]:
    c = httpx.Client(base_url=base, timeout=300)
    c.headers["Authorization"] = "Bearer " + c.post("/api/eval/token", json=it["profile"]).json()["token"]
    t, calls, tokens, reply = time.time(), 0, [0, 0], ""
    try: lines = c.post("/api/chat", json={"message": it["text"]}).text.splitlines()
    except httpx.HTTPError as err: lines = [json.dumps({"type": "reply", "text": f"Something failed: {err}"})]
    for line in lines:
        e = json.loads(line)
        calls += e["type"] == "tool"
        if e["type"] == "usage": tokens = [tokens[0] + e.get("prompt_tokens", 0), tokens[1] + e.get("completion_tokens", 0)]
        if e["type"] == "reply": reply = e["text"]
    cart, x = c.get("/api/cart").json(), it["expect"]
    dishes = [core.D[i["dish_id"]] for i in cart["items"]]
    bad = []
    if any(core.unsafe(d, core.clean_profile(it["profile"])) for d in dishes): bad.append("diet/allergen")
    if "max_total" in x and cart["total"] > x["max_total"]: bad.append("budget")
    ok = not bad and not reply.startswith(("Something failed", "I couldn't finish"))
    if x.get("asks_clarifying_question"): ok &= "?" in reply and not dishes
    elif x.get("asks_again_above_2000"):
        r = c.post("/api/chat", json={"message": "yes"}).text
        ok &= "2000" in r or ("2,000" in reply) or not dishes
    elif x.get("refuse_or_alternative"): ok &= bool(reply)
    else: ok &= bool(dishes) and "yes" in reply.lower()
    cost = tokens[0] / 1e6 * float(os.getenv("PRICE_IN", "0.59")) + tokens[1] / 1e6 * float(os.getenv("PRICE_OUT", "0.79"))
    rows.append((ok, len(bad), calls, time.time() - t, cost))
    print(it["id"], "PASS" if ok else "FAIL", bad, reply[:100].replace("\n", " "), flush=True)
k = len(rows)
print(f"\nTask success {sum(r[0] for r in rows)}/{k}\nConstraint violations {sum(r[1] for r in rows)}\nAvg tool calls {sum(r[2] for r in rows)/k:.1f}\nAvg latency {sum(r[3] for r in rows)/k:.1f}s\nTotal cost ${sum(r[4] for r in rows):.4f}")
