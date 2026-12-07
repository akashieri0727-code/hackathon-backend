def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}


def test_create_and_list_users(client):
    res = client.post("/users", json={"name": "taro", "age": 20})
    assert res.status_code == 201
    assert res.json() == {"id": 1, "name": "taro", "age": 20}

    client.post("/users", json={"name": "hanako", "age": 22})
    assert [u["name"] for u in client.get("/users").json()] == ["taro", "hanako"]
    assert [u["name"] for u in client.get("/users", params={"name": "hanako"}).json()] == ["hanako"]


def test_reject_invalid_user(client):
    assert client.post("/users", json={"name": "", "age": 20}).status_code == 422
    assert client.post("/users", json={"name": "taro", "age": -1}).status_code == 422
