# hackathon-backend

FastAPI + SQLAlchemy（非同期）+ MySQL のバックエンド。本番は Cloud Run + Cloud SQL で動かす。

## 構成

```
api/
  main.py       アプリ本体（CORS、起動時のテーブル作成）
  database.py   接続先を環境変数から組み立てる
  models.py     テーブル定義
  schemas.py    リクエスト・レスポンスの型
  routers/      エンドポイント
tests/          pytest（SQLiteで動く）
```

## ローカルで動かす

```bash
docker compose up --build
# http://localhost:8080/docs で API を試せる
```

## テスト

```bash
pip install -r requirements-dev.txt
pytest
```

GitHub に push すると、GitHub Actions（`.github/workflows/ci.yml`）でも同じテストが走る。

## 環境変数

| 名前 | 例（ローカル） | 例（Cloud Run） |
|---|---|---|
| `MYSQL_USER` | `uttc` | `uttc` |
| `MYSQL_PWD` | `localpass` | Cloud SQL で作ったユーザーのパスワード |
| `MYSQL_HOST` | `db:3306` | `/cloudsql/<Cloud SQL の接続名>` |
| `MYSQL_DATABASE` | `hackathon` | `hackathon` |
| `ALLOWED_ORIGINS` | `http://localhost:5173` | Vercel の公開URL（カンマ区切りで複数可） |

カリキュラムの Go 版では `MYSQL_HOST` を `unix(/cloudsql/接続名)` と書くが、この Python 版では `/cloudsql/接続名` だけを書く。

## Cloud Run へのデプロイ

1. Cloud Run の「接続」タブで、Cloud SQL のインスタンスを指定する
2. 上の表の環境変数を設定する
3. コンテナは `PORT`（既定 8080）で待ち受ける
