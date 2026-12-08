"""Firebase Authentication の IDトークンを検証する。

フロントは Firebase にログインして得た IDトークンを `Authorization: Bearer <token>` で送る。

ローカル開発とテストでは Firebase に繋がずに済むよう、環境変数 `AUTH_DEV_MODE=1` のときだけ
`Bearer dev:<uid>:<email>` という形の偽トークンを受け付ける。本番（Cloud Run）では設定しないこと。
"""

import os
from dataclasses import dataclass
from functools import cache

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

bearer = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class FirebaseUser:
    uid: str
    email: str
    email_verified: bool


def dev_mode() -> bool:
    return os.getenv("AUTH_DEV_MODE") == "1"


@cache
def _firebase_app():
    import firebase_admin

    # Cloud Run ではサービスアカウントの認証情報が自動で使われる
    project_id = os.getenv("FIREBASE_PROJECT_ID")
    return firebase_admin.initialize_app(options={"projectId": project_id} if project_id else None)


def verify_token(token: str) -> FirebaseUser:
    if dev_mode() and token.startswith("dev:"):
        _, uid, email = token.split(":", 2)
        return FirebaseUser(uid=uid, email=email, email_verified=True)

    from firebase_admin import auth

    try:
        decoded = auth.verify_id_token(token, app=_firebase_app())
    except Exception as e:  # 期限切れ・署名不正など、理由を問わず 401 にする
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "ログインし直してください") from e
    return FirebaseUser(
        uid=decoded["uid"],
        email=decoded.get("email", ""),
        email_verified=decoded.get("email_verified", False),
    )


async def get_firebase_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
) -> FirebaseUser:
    if credentials is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "ログインが必要です")
    return verify_token(credentials.credentials)
