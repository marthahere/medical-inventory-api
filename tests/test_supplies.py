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
