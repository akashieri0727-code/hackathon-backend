import os

# api を import する前に、テスト用のSQLiteと偽トークンの受け付けを設定する
os.environ["DATABASE_URL"] = "sqlite+aiosqlite:///./test.db"
os.environ["AUTH_DEV_MODE"] = "1"

import pytest
from fastapi.testclient import TestClient

from api.main import app
from helpers import auth


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c
    os.remove("test.db")


@pytest.fixture
def tokyo(client):
    return next(u for u in client.get("/universities").json() if u["name"] == "東京大学")


@pytest.fixture
def register(client, tokyo):
    """プロフィールを登録して、その人のヘッダーを返す"""

    def _register(uid: str, faculty_index: int = 0, grade: int = 4) -> dict[str, str]:
        faculties = client.get(f"/universities/{tokyo['id']}/faculties").json()
        headers = auth(uid)
        res = client.post(
            "/users/me",
            headers=headers,
            json={
                "display_name": uid,
                "university_id": tokyo["id"],
                "faculty_id": faculties[faculty_index]["id"],
                "grade": grade,
            },
        )
        assert res.status_code == 201, res.text
        return headers

    return _register


@pytest.fixture
def spot_id(client, tokyo):
    return client.get(f"/universities/{tokyo['id']}/spots").json()[0]["id"]
