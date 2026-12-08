from datetime import datetime, timedelta, timezone


def auth(uid: str, email: str | None = None) -> dict[str, str]:
    """Firebase の代わりに使う偽トークン（AUTH_DEV_MODE=1 のときだけ通る）"""
    return {"Authorization": f"Bearer dev:{uid}:{email or uid + '@g.ecc.u-tokyo.ac.jp'}"}


def future(days: int = 1) -> str:
    return (datetime.now(timezone.utc) + timedelta(days=days)).isoformat()


def item_body(**overrides):
    body = {
        "title": "線形代数の教科書",
        "description": "書き込み少しあり",
        "category": "教科書",
        "item_condition": "good",
        "price": 1500,
    }
    return body | overrides
