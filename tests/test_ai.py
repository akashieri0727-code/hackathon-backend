from api import gemini
from helpers import auth, future, item_body


def create(client, headers, title, category, **kw):
    res = client.post("/items", headers=headers, json=item_body(title=title, category=category, **kw))
    assert res.status_code == 201, res.text
    return res.json()


def test_price_estimate_depends_on_condition(client, register):
    headers = register("seller")

    def estimate(condition):
        res = client.post(
            "/ai/price-estimate",
            headers=headers,
            json={"title": "電子レンジ", "category": "家電", "item_condition": condition},
        )
        assert res.status_code == 200, res.text
        return res.json()

    new, poor = estimate("new"), estimate("poor")
    assert new["predicted_price"] > poor["predicted_price"] > 0
    assert new["predicted_price"] % 100 == 0
    assert new["group_name"]


def test_price_estimate_requires_profile(client):
    res = client.post(
        "/ai/price-estimate", headers=auth("nobody"), json={"title": "傘", "category": "生活用品", "item_condition": "good"}
    )
    assert res.status_code == 403


def test_created_item_gets_predicted_price_and_group(client, register):
    headers = register("seller")
    item = create(client, headers, "電気ケトル", "家電")
    assert item["predicted_price"] > 0
    detail = client.get(f"/items/{item['id']}", headers=headers).json()
    assert detail["group_name"]


def test_similar_items_prefers_same_kind(client, register):
    seller = register("seller")
    buyer = register("buyer", faculty_index=1, grade=1)
    kettle = create(client, seller, "電気ケトル", "家電")
    microwave = create(client, seller, "電子レンジ", "家電")
    book = create(client, seller, "ミクロ経済学", "教科書・参考書")

    res = client.get(f"/ai/items/{kettle['id']}/similar", headers=buyer)
    assert res.status_code == 200
    ids = [i["id"] for i in res.json()]
    assert microwave["id"] in ids
    assert book["id"] not in ids
    assert kettle["id"] not in ids


def test_recommendations_follow_purchases(client, register, spot_id):
    seller = register("seller")
    buyer = register("buyer", faculty_index=1, grade=1)
    kettle = create(client, seller, "電気ケトル", "家電")
    microwave = create(client, seller, "電子レンジ", "家電")
    create(client, seller, "ミクロ経済学", "教科書・参考書")

    res = client.post("/orders", headers=buyer, json={"item_id": kettle["id"], "spot_id": spot_id, "handover_at": future()})
    assert res.status_code == 201, res.text

    recs = client.get("/ai/recommendations", headers=buyer).json()
    assert recs[0]["item"]["id"] == microwave["id"]
    assert "電気ケトル" in recs[0]["reason"]


def test_recommendations_for_new_student_use_faculty(client, register, tokyo):
    seller = register("seller")
    freshman = register("freshman", faculty_index=1, grade=1)
    faculty_id = client.get("/users/me", headers=freshman).json()["faculty_id"]
    item = create(client, seller, "白衣", "衣類", target_faculty_id=faculty_id)

    recs = client.get("/ai/recommendations", headers=freshman).json()
    assert [r["item"]["id"] for r in recs] == [item["id"]]
    assert recs[0]["reason"] == "あなたの学部向け"


def test_description_uses_gemini(client, register, monkeypatch):
    headers = register("seller")
    calls = []

    async def fake(title, category, condition, faculty):
        calls.append((title, category, condition, faculty))
        return "下書きです"

    monkeypatch.setattr(gemini, "draft_description", fake)
    res = client.post(
        "/ai/description", headers=headers, json={"title": "白衣", "category": "衣類", "item_condition": "good"}
    )
    assert res.status_code == 200
    assert res.json() == {"description": "下書きです"}
    assert calls == [("白衣", "衣類", "目立った傷や汚れなし", None)]


def test_description_reports_when_gemini_is_down(client, register, monkeypatch):
    headers = register("seller")

    async def broken(*args):
        raise gemini.GeminiUnavailable("down")

    monkeypatch.setattr(gemini, "draft_description", broken)
    res = client.post(
        "/ai/description", headers=headers, json={"title": "白衣", "category": "衣類", "item_condition": "good"}
    )
    assert res.status_code == 503
