gloves = {"name": "gloves", "unit": "box"}

def test_no_token_gets_401(client):
    assert client.get("/supplies").status_code == 401

def test_create_and_list(client, make_user):
    auth = make_user()
    assert client.post("/supplies", json=gloves, headers=auth).status_code == 201
    names = [s["name"] for s in client.get("/supplies", headers=auth).json()]
    assert names == ["gloves"]

def test_duplicate_name_gets_409(client, make_user):
    auth = make_user()
    client.post("/supplies", json=gloves, headers=auth)
    assert client.post("/supplies", json=gloves, headers=auth).status_code == 409

def test_user_b_cannot_see_user_a_supplies(client, make_user):
    a = make_user("a@example.com")
    b = make_user("b@example.com")
    made = client.post("/supplies", json=gloves, headers=a).json()
    assert client.get("/supplies", headers=b).json() == []
    assert client.get(f"/supplies/{made['id']}", headers=b).status_code == 404

def add_stock(client, auth, supply_id, delta, key):
    return client.post(
        f"/supplies/{supply_id}/movements",
        json={"delta": delta, "reason": "test"},
        headers={**auth, "Idempotency-Key": key},
    )

def test_same_key_twice_only_counts_once(client, make_user):
    auth = make_user()
    sid = client.post("/supplies", json=gloves, headers=auth).json()["id"]
    assert add_stock(client, auth, sid, 10, "k1").status_code == 201
    assert add_stock(client, auth, sid, 10, "k1").status_code == 200
    assert client.get(f"/supplies/{sid}", headers=auth).json()["stock"] == 10

def test_cant_use_more_than_you_have(client, make_user):
    auth = make_user()
    sid = client.post("/supplies", json=gloves, headers=auth).json()["id"]
    add_stock(client, auth, sid, 5, "k1")
    r = add_stock(client, auth, sid, -6, "k2")
    assert r.status_code == 409
    assert r.json()["error"] == "insufficient_stock"
    assert client.get(f"/supplies/{sid}", headers=auth).json()["stock"] == 5

def test_cant_add_stock_to_someone_elses_supply(client, make_user):
    a = make_user("a@example.com")
    b = make_user("b@example.com")
    sid = client.post("/supplies", json=gloves, headers=a).json()["id"]
    assert add_stock(client, b, sid, 5, "k1").status_code == 404
