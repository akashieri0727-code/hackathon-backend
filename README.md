# hackathon-backend

FastAPI + SQLAlchemy（非同期）+ MySQL のバックエンド。本番は Cloud Run + Cloud SQL で動かす。

## 構成

```
api/
  main.py       アプリ本体（CORS、起動時のテーブル作成）
  database.py   接続先を環境変数から組み立てる
  models.py     テーブル定義
  seed.py       大学・学部・受け渡しスポットの初期データ
  auth.py       Firebase の IDトークン検証
  schemas.py    リクエスト・レスポンスの型
  routers/      エンドポイント
tests/          pytest（SQLiteで動く）
```

## ローカルで動かす

```bash
docker compose up --build
# テーブル定義を変えたときは docker compose down -v で作り直す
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
| `FIREBASE_PROJECT_ID` | （不要） | Firebase のプロジェクトID |
| `AUTH_DEV_MODE` | `1`（偽トークン `Bearer dev:<uid>:<email>` を受け付ける） | **設定しない** |
| `REQUIRE_UNIVERSITY_EMAIL` | （不要） | 既定は大学メール必須。`0` で外す |

カリキュラムの Go 版では `MYSQL_HOST` を `unix(/cloudsql/接続名)` と書くが、この Python 版では `/cloudsql/接続名` だけを書く。

## Cloud Run へのデプロイ

1. Cloud Run の「接続」タブで、Cloud SQL のインスタンスを指定する
2. 上の表の環境変数を設定する
3. コンテナは `PORT`（既定 8080）で待ち受ける

## 機械学習と Gemini

| 機能 | 種類 | 中身 | API |
|---|---|---|---|
| 価格の目安 | 教師あり学習 | 商品名（文字n-gramのTF-IDF）・カテゴリ・状態 → log(価格) を Ridge 回帰 | `POST /ai/price-estimate`、出品時に `predicted_price` に保存 |
| 商品のグループ分け・レコメンド | 教師なし学習 | 商品名（状態を表す言葉を除く）＋カテゴリ → KMeans（グループ数はシルエット係数で選択）。同じグループ・特徴の近さで「似ている商品」「あなたへのおすすめ」を出す | `GET /ai/items/{id}/similar`、`GET /ai/recommendations`、出品時に `cluster_id` に保存 |
| 説明文の下書き | Gemini（Vertex AI） | 商品名・カテゴリ・状態・対象学部から、先輩→後輩向けの説明文を下書き | `POST /ai/description` |

- データ: 日本の大学の学用品が対象で、MerRec 等（英語・米ドル）とは商品も価格帯も合わないため、要件の「自前で用意しても構わない」に沿って学用品カタログ（定価）と状態別の中古相場の割合から 3,000 件を作成（`ml/make_dataset.py`）
- 学習: `python ml/make_dataset.py && python ml/train.py`（モデルは `api/ml_models/`、評価は `ml/metrics.json`）
- 評価（テスト600件）: 価格の平均絶対誤差 約500円（カテゴリの中央値で答えるだけだと約1,800円）、誤差率の中央値 13%
- Gemini は Cloud Run のサービスアカウントで Vertex AI を呼ぶ（APIキー不要）。Vertex AI API の有効化が必要。モデルは `GEMINI_MODEL` で変更可
