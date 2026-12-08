from helpers import auth, future, item_body


def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}


def test_public_master_data(client, tokyo):
    assert tokyo["email_domain"] == "u-tokyo.ac.jp"
    faculties = client.get(f"/universities/{tokyo['id']}/faculties").json()
    assert "工学部" in [f["name"] for f in faculties]
    spots = client.get(f"/universities/{tokyo['id']}/spots").json()
    assert {s["campus"] for s in spots} >= {"駒場", "本郷"}
    assert client.get("/universities/999/spots").status_code == 404


class TestProfile:
    def test_login_required(self, client):
        assert client.get("/users/me").status_code == 401
        assert client.get("/items").status_code == 401

    def test_profile_required_before_using_app(self, client):
        assert client.get("/items", headers=auth("newbie")).status_code == 403

    def test_register_and_get(self, client, register):
        headers = register("senpai")
        me = client.get("/users/me", headers=headers).json()
        assert me["display_name"] == "senpai"
        assert me["email"] == "senpai@g.ecc.u-tokyo.ac.jp"

    def test_register_twice(self, client, register, tokyo):
        headers = register("senpai")
        res = client.post("/users/me", headers=headers, json={"display_name": "x", "university_id": tokyo["id"]})
        assert res.status_code == 409

    def test_reject_other_university_email(self, client, tokyo):
        res = client.post(
            "/users/me",
            headers=auth("outsider", "outsider@gmail.com"),
            json={"display_name": "outsider", "university_id": tokyo["id"]},
        )
        assert res.status_code == 403

    def test_allow_any_email_when_disabled(self, client, tokyo, monkeypatch):
        monkeypatch.setenv("REQUIRE_UNIVERSITY_EMAIL", "0")
        res = client.post(
            "/users/me",
            headers=auth("judge", "judge@gmail.com"),
            json={"display_name": "judge", "university_id": tokyo["id"]},
        )
        assert res.status_code == 201


class TestItems:
    def test_create_and_list(self, client, register):
        seller = register("senpai")
        res = client.post("/items", headers=seller, json=item_body())
        assert res.status_code == 201
        assert res.json()["status"] == "on_sale"

        buyer = register("kohai")
        assert [i["title"] for i in client.get("/items", headers=buyer).json()] == ["線形代数の教科書"]

    def test_invalid_item(self, client, register):
        seller = register("senpai")
        assert client.post("/items", headers=seller, json=item_body(price=-1)).status_code == 422
        assert client.post("/items", headers=seller, json=item_body(item_condition="?")).status_code == 422
        assert client.post("/items", headers=seller, json=item_body(target_faculty_id=999)).status_code == 422

    def test_filter(self, client, register, tokyo):
        faculties = client.get(f"/universities/{tokyo['id']}/faculties").json()
        engineering = next(f["id"] for f in faculties if f["name"] == "工学部")
        law = next(f["id"] for f in faculties if f["name"] == "法学部")
        seller = register("senpai")
        client.post("/items", headers=seller, json=item_body(title="製図用具", target_faculty_id=engineering))
        client.post("/items", headers=seller, json=item_body(title="六法", target_faculty_id=law))
        client.post("/items", headers=seller, json=item_body(title="電気ケトル", category="家電"))

        def titles(**params):
            return sorted(i["title"] for i in client.get("/items", headers=seller, params=params).json())

        # 学部で絞ると、全学部向け（電気ケトル）も出る
        assert titles(faculty_id=engineering) == ["製図用具", "電気ケトル"]
        assert titles(category="家電") == ["電気ケトル"]
        assert titles(q="六") == ["六法"]
        assert titles(q="%") == []


class TestOrders:
    def test_buy_and_complete(self, client, register, spot_id):
        seller = register("senpai")
        buyer = register("kohai")
        item_id = client.post("/items", headers=seller, json=item_body()).json()["id"]

        res = client.post("/orders", headers=buyer, json={"item_id": item_id, "spot_id": spot_id, "handover_at": future()})
        assert res.status_code == 201
        order = res.json()
        assert order["status"] == "reserved" and order["price"] == 1500

        # 売れた商品は一覧から消え、もう買えない
        assert client.get("/items", headers=buyer).json() == []
        other = register("other")
        res = client.post("/orders", headers=other, json={"item_id": item_id, "spot_id": spot_id, "handover_at": future()})
        assert res.status_code == 409

        # 受け取り完了は買い手だけ
        assert client.patch(f"/orders/{order['id']}", headers=seller, json={"status": "completed"}).status_code == 403
        res = client.patch(f"/orders/{order['id']}", headers=buyer, json={"status": "completed"})
        assert res.json()["status"] == "completed"
        assert res.json()["completed_at"] is not None

        assert len(client.get("/users/me/orders", headers=seller).json()) == 1
        assert client.get("/users/me/orders", headers=other).json() == []

    def test_cannot_buy_own_item(self, client, register, spot_id):
        seller = register("senpai")
        item_id = client.post("/items", headers=seller, json=item_body()).json()["id"]
        res = client.post("/orders", headers=seller, json={"item_id": item_id, "spot_id": spot_id, "handover_at": future()})
        assert res.status_code == 422

    def test_handover_must_be_future(self, client, register, spot_id):
        seller = register("senpai")
        buyer = register("kohai")
        item_id = client.post("/items", headers=seller, json=item_body()).json()["id"]
        res = client.post("/orders", headers=buyer, json={"item_id": item_id, "spot_id": spot_id, "handover_at": future(-1)})
        assert res.status_code == 422

    def test_cancel_returns_item_to_sale(self, client, register, spot_id):
        seller = register("senpai")
        buyer = register("kohai")
        item_id = client.post("/items", headers=seller, json=item_body()).json()["id"]
        order_id = client.post(
            "/orders", headers=buyer, json={"item_id": item_id, "spot_id": spot_id, "handover_at": future()}
        ).json()["id"]

        res = client.patch(f"/orders/{order_id}", headers=seller, json={"status": "cancelled"})
        assert res.json()["status"] == "cancelled"
        assert [i["id"] for i in client.get("/items", headers=buyer).json()] == [item_id]
        # 終わった取引はもう変えられない
        assert client.patch(f"/orders/{order_id}", headers=buyer, json={"status": "completed"}).status_code == 409

    def test_specify_exactly_one_target(self, client, register, spot_id):
        buyer = register("kohai")
        res = client.post("/orders", headers=buyer, json={"spot_id": spot_id, "handover_at": future()})
        assert res.status_code == 422


class TestBundles:
    def test_bundle_lifecycle(self, client, register, spot_id):
        seller = register("senpai")
        buyer = register("kohai")
        ids = [client.post("/items", headers=seller, json=item_body(title=t, price=p)).json()["id"]
               for t, p in [("電気ケトル", 1000), ("炊飯器", 3000), ("六法", 500)]]

        res = client.post(
            "/bundles",
            headers=seller,
            json={"title": "一人暮らしスタートセット", "price": 3500, "item_ids": ids[:2]},
        )
        assert res.status_code == 201
        bundle = res.json()
        assert bundle["items_total"] == 4000

        # セットに入った商品は単品の一覧から消え、単品では買えない
        assert [i["title"] for i in client.get("/items", headers=buyer).json()] == ["六法"]
        res = client.post("/orders", headers=buyer, json={"item_id": ids[0], "spot_id": spot_id, "handover_at": future()})
        assert res.status_code == 404
        # 同じ商品を別のセットにも入れることはできない
        res = client.post("/bundles", headers=seller, json={"title": "x", "price": 1, "item_ids": [ids[0], ids[2]]})
        assert res.status_code == 422

        res = client.post("/orders", headers=buyer, json={"bundle_id": bundle["id"], "spot_id": spot_id, "handover_at": future()})
        assert res.status_code == 201
        assert res.json()["price"] == 3500
        detail = client.get(f"/bundles/{bundle['id']}", headers=buyer).json()
        assert detail["status"] == "sold"
        assert {i["status"] for i in detail["items"]} == {"sold"}

    def test_cannot_bundle_others_items(self, client, register):
        seller = register("senpai")
        other = register("other")
        mine = client.post("/items", headers=seller, json=item_body()).json()["id"]
        theirs = client.post("/items", headers=other, json=item_body()).json()["id"]
        res = client.post("/bundles", headers=seller, json={"title": "x", "price": 1, "item_ids": [mine, theirs]})
        assert res.status_code == 422


class TestHandoverChain:
    def test_relist_keeps_history(self, client, register, spot_id):
        """先輩 → 後輩 → さらに後輩、と引き継がれた履歴が見える"""
        first = register("first", grade=4)
        second = register("second", grade=1)
        third = register("third", grade=1)

        item_id = client.post("/items", headers=first, json=item_body()).json()["id"]
        order_id = client.post(
            "/orders", headers=second, json={"item_id": item_id, "spot_id": spot_id, "handover_at": future()}
        ).json()["id"]

        # 受け取る前は、引き継ぎ元として指定できない
        res = client.post("/items", headers=second, json=item_body(previous_item_id=item_id))
        assert res.status_code == 422

        client.patch(f"/orders/{order_id}", headers=second, json={"status": "completed"})
        relisted = client.post("/items", headers=second, json=item_body(previous_item_id=item_id)).json()

        detail = client.get(f"/items/{relisted['id']}", headers=third).json()
        assert detail["seller"]["display_name"] == "second"
        assert "email" not in detail["seller"]
        assert [(h["item_id"], h["seller_grade"]) for h in detail["history"]] == [(item_id, 4)]

        # 他人が買った物は引き継ぎ元にできない
        res = client.post("/items", headers=third, json=item_body(previous_item_id=item_id))
        assert res.status_code == 422


class TestCampusMap:
    def test_completed_spots_fill_in(self, client, register, tokyo):
        spots = client.get(f"/universities/{tokyo['id']}/spots").json()
        seller = register("senpai")
        buyer = register("kohai")

        empty = client.get("/users/me/campus-map", headers=buyer).json()
        assert empty["completed_count"] == 0
        assert empty["total_count"] == len(spots)

        for spot in spots[:2]:
            item_id = client.post("/items", headers=seller, json=item_body()).json()["id"]
            order_id = client.post(
                "/orders", headers=buyer, json={"item_id": item_id, "spot_id": spot["id"], "handover_at": future()}
            ).json()["id"]
            client.patch(f"/orders/{order_id}", headers=buyer, json={"status": "completed"})

        # 予約しただけ（未完了）のスポットは数えない
        item_id = client.post("/items", headers=seller, json=item_body()).json()["id"]
        client.post("/orders", headers=buyer, json={"item_id": item_id, "spot_id": spots[2]["id"], "handover_at": future()})

        for headers in (buyer, seller):  # 買い手にも売り手にも記録される
            campus_map = client.get("/users/me/campus-map", headers=headers).json()
            assert campus_map["completed_count"] == 2
            assert [s["completed"] for s in campus_map["spots"][:3]] == [True, True, False]
            assert campus_map["completion_rate"] == 2 / len(spots)


def test_datetimes_are_returned_as_utc(client, register):
    seller = register("senpai")
    created_at = client.post("/items", headers=seller, json=item_body()).json()["created_at"]
    assert created_at.endswith("Z") or created_at.endswith("+00:00")
