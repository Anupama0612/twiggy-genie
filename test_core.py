import os; os.environ["DB"] = ":memory:"
import core, pytest
def test_guardrails():
    u = core.create_user({"diet": "veg", "allergens": ["dairy"], "city": "Pune"})
    bad = next(d for d in core.D.values() if "dairy" in d["allergens"])
    with pytest.raises(ValueError): core.add(u, bad["id"])
    with pytest.raises(ValueError): core.place(u, "made-up")
def test_confirmation_single_use():
    u = core.create_user({"diet": "veg", "city": "Pune"})
    core.add(u, core.search(u)[0]["dish_id"])
    cid = core.preview(u)["confirmation_id"]
    core.place(u, cid)
    with pytest.raises(ValueError): core.place(u, cid)
