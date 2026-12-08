# 設計（たたき台）

## コンセプト

大学の中で、卒業・引っ越しする先輩の持ち物を、入学・新生活を始める後輩へ引き継ぐフリマ。
新生活の準備で忙しい時期の「荷物整理」と「必要な物をそろえる」の手間とストレスを減らす。

## 決めたこと（2026-12-08）

- 商品の「どの学部向けか」は出品者が選ぶ（任意。全学部向けも可）
- 受け渡しは学内での手渡しに限る。受け渡し場所は大学ごとに用意したスポットから選ぶ
- 受け渡しを完了したスポットが「キャンパス図鑑」に記録され、制覇率で学内をどれだけ知っているかが分かる
- 新入生の準備リストは、ログインしなくても見られる公開ページにする
- 商品画像は Cloud Storage。12/9 23:59 までに間に合わなければ後から足す

## 画面と流れ

```
新入生の準備リスト（公開・ログイン不要）: 大学と学部を選ぶ → Geminiが必要な物のリスト → 各項目に学内の出品を表示
ログイン / 新規登録（大学メールで確認、大学・学部・学年を登録）
  └─ ホーム（自分の大学の出品一覧・学部で絞り込み）
       ├─ 商品詳細（相場との比較、引き継ぎ履歴）→ 購入確認（受け渡しスポットと日時を選ぶ）→ 取引 → 受け渡し完了
       ├─ 出品（写真 → Geminiが商品名・説明・カテゴリを入力 → 予測価格を表示 → 対象学部 → 受け渡しスポット候補 → 出品）
       ├─ セット出品（自分の出品から選ぶ／クラスタリングで「まとめられそうな組み合わせ」を提案 → Geminiがセット名と説明を作る）
       ├─ キャンパス図鑑（大学のスポット一覧。受け渡しを完了した場所が埋まっていく・制覇率）
       └─ マイページ（出品中・購入した物・引き継いだ物）
```

## データベース（ER）

```
universities (id, name, email_domain)
faculties    (id, university_id → universities, name)
users        (id, firebase_uid UNIQUE, email, display_name, university_id → universities, faculty_id → faculties, grade, created_at)

spots        (id, university_id → universities, name, description, campus)   -- 受け渡しスポット（例: 本郷・総合図書館前）

items        (id, seller_id → users, university_id → universities, target_faculty_id → faculties NULL,
              title, description, category, item_condition,
              price, predicted_price, image_url, cluster_id,
              previous_item_id → items NULL,   -- 引き継ぎ履歴（前の持ち主のときの出品）
              status ENUM('on_sale','sold'), created_at)

bundles      (id, seller_id → users, university_id → universities, title, description, price, target_faculty_id → faculties NULL,
              status ENUM('on_sale','sold'), created_at)
bundle_items (bundle_id → bundles, item_id → items)  PK(bundle_id, item_id)

orders       (id, buyer_id → users, seller_id → users, item_id → items NULL, bundle_id → bundles NULL, price,
              spot_id → spots, handover_at,
              status ENUM('reserved','completed','cancelled'), completed_at, created_at)
              -- item_id と bundle_id はどちらか一方だけ入る
```

キャンパス図鑑は新しいテーブルを作らず、`orders` の status='completed' から「自分が買い手か売り手として受け渡しを完了した spot_id」を集計して出す。

インデックス: `items(university_id, status, created_at)`、`items(seller_id)`、`orders(buyer_id)`

## API（REST）

| メソッド | パス | 内容 |
|---|---|---|
| POST | /users/me | 初回ログイン時にプロフィール登録（大学メールのドメインを検証） |
| GET | /users/me | 自分のプロフィール |
| GET | /items?faculty_id=&category=&q= | 自分の大学の出品一覧 |
| GET | /items/{id} | 商品詳細（引き継ぎ履歴を含む） |
| GET | /users/me/items, /users/me/orders | マイページ（自分の出品・取引） |
| POST | /items | 出品 |
| POST | /ai/listing-draft | 写真から商品名・説明・カテゴリの下書き（Gemini） |
| POST | /ai/price | 予測価格（教師あり） |
| GET | /bundles/suggestions | 自分の出品からセットの組み合わせを提案（教師なし） |
| POST | /bundles | セット出品（Geminiがセット名と説明を作る） |
| GET | /bundles, /bundles/{id} | セット一覧・詳細 |
| POST | /orders | 購入（決済なし） |
| PATCH | /orders/{id} | 受け取り完了（買い手）／取り消し（どちらからでも、出品中に戻る） |
| GET | /universities, /universities/{id}/faculties, /universities/{id}/spots | 大学・学部・スポット（公開） |
| POST | /ai/starter-list | 大学と学部から新入生の準備リストを作り、学内の出品と突き合わせる（Gemini、公開・ログイン不要） |
| GET | /users/me/campus-map | キャンパス図鑑（スポットごとの受け渡し完了の有無と制覇率） |

実装済み（2026-12-08）: AI以外のすべて（/ai/*、/bundles/suggestions は未実装）

ルール:
- セットに入っている商品は単品では買えない（一覧にも出さない）
- 引き継ぎ元（previous_item_id）には、自分が受け取り完了した商品だけを指定できる
- 大学メールのドメインと、メール確認済みかを登録時に確かめる（`REQUIRE_UNIVERSITY_EMAIL=0` で外せる。審査員に試してもらう用）

認証: フロントで Firebase Authentication にログインし、IDトークンを `Authorization: Bearer` で送る。バックエンドは firebase-admin で検証する。

## 機械学習

| 種類 | 内容 | データ | 使う場所 |
|---|---|---|---|
| 教師あり | 価格予測（カテゴリ・ブランド・状態・商品名 → 価格） | MerRec の一部 | 出品画面の「相場」、セットの「単品合計との比較」 |
| 教師なし | 商品の用途クラスタリング（商品名＋カテゴリの埋め込み → クラスタ） | MerRec の一部 | 出品時に cluster_id を付ける → セットの提案 |

学習はノートブックで行い、学習済みモデルをファイルにしてバックエンドで読み込む。
MerRec はドル建てなので、表示は固定レートで円に換算する（発表で明記する）。

## 構成

```
React (Vercel) ──HTTPS──> FastAPI (Cloud Run) ──Unixソケット──> Cloud SQL (MySQL)
                                  ├─ Gemini API
                                  ├─ Cloud Storage（商品画像）
                                  └─ 学習済みモデル（コンテナに同梱）
```
