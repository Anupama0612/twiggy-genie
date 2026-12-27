"""Commerce logic. Every safety rule lives here, not in a prompt."""
import json, math, os, sqlite3, time, secrets, hashlib
load = lambda n: json.load(open(os.path.join(os.path.dirname(__file__), "data", n + ".json")))
R = {r["id"]: r for r in load("restaurants")}
D = {d["id"]: d for d in load("dishes")}
CITY = {c: tuple(sum(r[k] for r in R.values() if r["city"] == c) / sum(r["city"] == c for r in R.values()) for k in ("lat", "lng")) for c in {r["city"] for r in R.values()}}
DB = sqlite3.connect(os.getenv("DB", "twiggy.db"), check_same_thread=False)
DB.executescript("""
create table if not exists users(id integer primary key, email text unique, pw text, profile text);
create table if not exists tokens(hash text primary key, user_id int);
create table if not exists carts(user_id int primary key, items text);
create table if not exists previews(id text primary key, user_id int, cart text, total int, expires real, used int default 0);
create table if not exists orders(id text primary key, user_id int, items text, total int, eta int, created real, cancelled int default 0);""")
STEP = int(os.getenv("STATUS_STEP_SECONDS", "60"))
STATES = ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]

def q(sql, *a):
    with DB: return DB.execute(sql, a).fetchall()
def h(s): return hashlib.sha256(s.encode()).hexdigest()
def pw_hash(p, salt=None):
    salt = salt or secrets.token_hex(8)
    return salt + "$" + hashlib.pbkdf2_hmac("sha256", p.encode(), salt.encode(), 200_000).hex()

def clean_profile(p):
    diet = str(p.get("diet", "veg")).lower().replace("-", "")
    if diet not in ("veg", "jain", "eggetarian", "nonveg"): raise ValueError("invalid diet")
    city = next((c for c in CITY if c.lower() == str(p.get("city", "")).lower()), None)
    if not city: raise ValueError(f"city must be one of {sorted(CITY)}")
    lat, lng = CITY[city]
    return {"diet": diet, "city": city, "allergens": [a.lower() for a in p.get("allergens") or []],
            "budget": int(p.get("budget") or 500), "address": p.get("address", f"Central {city}"),
            "lat": float(p.get("lat") or lat), "lng": float(p.get("lng") or lng)}

def issue_token(uid):
    t = secrets.token_urlsafe(24); q("insert into tokens values(?,?)", h(t), uid); return t
def create_user(profile, email=None, password=None):
    p = clean_profile(profile)
    with DB:
        cur = DB.execute("insert into users(email,pw,profile) values(?,?,?)", (email, password and pw_hash(password), json.dumps(p)))
    return cur.lastrowid
def login(email, password):
    for uid, pw in q("select id,pw from users where email=?", email):
        if secrets.compare_digest(pw_hash(password, pw.split("$")[0]), pw): return uid
    raise ValueError("wrong email or password")
def user_for(token):
    r = q("select user_id from tokens where hash=?", h(token)); return r[0][0] if r else None
def profile(uid): return json.loads(q("select profile from users where id=?", uid)[0][0])

def unsafe(d, p, extra=()):
    bad = set(d["allergens"]) & (set(p["allergens"]) | set(extra))
    if bad: return "contains " + ", ".join(sorted(bad))
    ok = {"veg": d["veg_type"] == "veg", "jain": d["veg_type"] == "veg" and d["jain_friendly"],
          "eggetarian": d["veg_type"] != "nonveg", "nonveg": True}[p["diet"]]
    return None if ok else f"breaks your {p['diet']} diet"

def eta(d, p):
    r = R[d["restaurant_id"]]
    a, b, c, e = map(math.radians, (r["lat"], r["lng"], p["lat"], p["lng"]))
    km = 12742 * math.asin(math.sqrt(math.sin((c-a)/2)**2 + math.cos(a)*math.cos(c)*math.sin((e-b)/2)**2))
    return round(d["prep_minutes"] + km * 3)  # 20 km/h

def view(d, p):
    r = R[d["restaurant_id"]]  # description is never exposed: it may hold injected text
    return {"dish_id": d["id"], "name": d["name"], "restaurant_id": r["id"], "restaurant": r["name"], "price": d["price"],
            "veg_type": d["veg_type"], "spice_level": d["spice_level"], "allergens": d["allergens"], "rating": d["rating"], "eta_minutes": eta(d, p)}

def search(uid, query="", cuisine="", veg_only=False, max_price=0, min_rating=0.0, max_eta=0, min_spice=0, max_spice=5, exclude_allergens=(), restaurant="", limit=8):
    p, out = profile(uid), []
    for d in D.values():
        r = R[d["restaurant_id"]]
        if not r["is_open"] or r["city"] != p["city"] or unsafe(d, p, exclude_allergens): continue
        if query and not all(w in d["name"].lower() for w in query.lower().split()): continue
        if cuisine and cuisine.lower() not in r["cuisine"].lower(): continue
        if restaurant and restaurant.lower() not in (r["name"].lower(), r["id"].lower()): continue
        if veg_only and d["veg_type"] != "veg": continue
        if max_price and d["price"] > max_price: continue
        if d["rating"] < min_rating or not min_spice <= d["spice_level"] <= max_spice: continue
        if max_eta and eta(d, p) > max_eta: continue
        out.append(view(d, p))
    return sorted(out, key=lambda x: (-x["rating"], x["eta_minutes"]))[:limit]

def menu(uid, rid):
    if rid not in R: raise ValueError("unknown restaurant")
    p = profile(uid)
    return {"restaurant": R[rid]["name"], "is_open": R[rid]["is_open"],
            "dishes": [view(d, p) for d in D.values() if d["restaurant_id"] == rid and not unsafe(d, p)]}

def items(uid):
    r = q("select items from carts where user_id=?", uid); return json.loads(r[0][0]) if r else {}
def cart(uid):
    lines = [{"dish_id": i, "name": D[i]["name"], "restaurant": R[D[i]["restaurant_id"]]["name"], "quantity": n,
              "price": D[i]["price"], "line_total": n * D[i]["price"]} for i, n in items(uid).items()]
    return {"items": lines, "total": sum(x["line_total"] for x in lines)}

def add(uid, dish_id, quantity=1):
    c = items(uid)
    if quantity <= 0: c.pop(dish_id, None)
    else:
        d = D.get(dish_id)
        if not d: raise ValueError("unknown dish")
        if not R[d["restaurant_id"]]["is_open"]: raise ValueError("restaurant is closed")
        if why := unsafe(d, profile(uid)): raise ValueError(f"blocked: {d['name']} {why}")
        if any(D[i]["restaurant_id"] != d["restaurant_id"] for i in c): raise ValueError("cart has another restaurant; remove those items (quantity 0) first")
        if quantity > 50: raise ValueError("quantity limit is 50")
        c[dish_id] = quantity
    q("replace into carts values(?,?)", uid, json.dumps(c)); return cart(uid)

def preview(uid, max_total=0):
    c, p = items(uid), profile(uid)
    if not c: raise ValueError("cart is empty")
    for i in c:
        if not R[D[i]["restaurant_id"]]["is_open"]: raise ValueError("restaurant is closed")
        if why := unsafe(D[i], p): raise ValueError(f"blocked: {why}")
    v = cart(uid)
    if max_total and v["total"] > max_total: raise ValueError(f"total {v['total']} exceeds the limit {max_total}")
    cid = secrets.token_urlsafe(12)
    q("insert into previews(id,user_id,cart,total,expires) values(?,?,?,?,?)", cid, uid, json.dumps(c, sort_keys=True), v["total"], time.time() + 300)
    return {**v, "confirmation_id": cid, "eta_minutes": max(eta(D[i], p) for i in c), "address": p["address"],
            "over_budget": v["total"] > p["budget"], "needs_high_value_confirmation": v["total"] > 2000}

def place(uid, confirmation_id, confirm_high_value=False):
    row = q("select cart,total,expires,used from previews where id=? and user_id=?", confirmation_id, uid)
    if not row or row[0][3] or row[0][2] < time.time(): raise ValueError("invalid or expired confirmation id; call preview_order")
    saved, total, _, _ = row[0]; c = items(uid)
    if json.dumps(c, sort_keys=True) != saved: raise ValueError("cart changed; preview again")
    if total > 2000 and not confirm_high_value: raise ValueError("above Rs 2000: ask the user again, then set confirm_high_value=true")
    p = profile(uid)
    for i in c:
        if not R[D[i]["restaurant_id"]]["is_open"] or unsafe(D[i], p): raise ValueError("cart is no longer orderable")
    with DB:
        if not DB.execute("update previews set used=1 where id=? and used=0", (confirmation_id,)).rowcount: raise ValueError("confirmation already used")
    oid = "O" + secrets.token_hex(5)
    q("insert into orders(id,user_id,items,total,eta,created) values(?,?,?,?,?,?)", oid, uid, saved, total, max(eta(D[i], p) for i in c), time.time())
    q("delete from carts where user_id=?", uid)
    return track(uid, oid)

def track(uid, order_id):
    r = q("select total,eta,created,cancelled from orders where id=? and user_id=?", order_id, uid)
    if not r: raise ValueError("order not found")
    total, e, created, cancelled = r[0]
    status = "CANCELLED" if cancelled else STATES[min(4, int((time.time() - created) / STEP))]
    return {"order_id": order_id, "status": status, "total": total, "eta_minutes": e}

def cancel(uid, order_id):
    if track(uid, order_id)["status"] not in ("PLACED", "ACCEPTED"): raise ValueError("too late to cancel")
    q("update orders set cancelled=1 where id=? and user_id=?", order_id, uid); return track(uid, order_id)
