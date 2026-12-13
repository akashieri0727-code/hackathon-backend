"""2つのモデルを学習して api/ml_models/ に保存する

- 教師あり学習: 価格の目安（商品名・カテゴリ・状態 → 価格）。Ridge回帰を log(価格) で学習
- 教師なし学習: 商品のグループ分け（商品名＋カテゴリの文字n-gram → KMeans）。
  同じグループの商品を「似ている商品」「あなたへのおすすめ」として出す

    python ml/make_dataset.py && python ml/train.py
"""

import json
from collections import Counter
from pathlib import Path

import sys

import joblib
import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.compose import ColumnTransformer
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics import mean_absolute_error, silhouette_score
from sklearn.model_selection import train_test_split
from sklearn.linear_model import Ridge
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import Normalizer, OneHotEncoder

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from api.ml_features import clean_title  # noqa: E402
OUT = ROOT / "api" / "ml_models"


def price_model() -> Pipeline:
    features = ColumnTransformer([
        ("title", TfidfVectorizer(analyzer="char_wb", ngram_range=(1, 3), min_df=2), "title"),
        ("category", OneHotEncoder(handle_unknown="ignore"), ["category"]),
        ("condition", OneHotEncoder(handle_unknown="ignore"), ["item_condition"]),
    ])
    return Pipeline([("features", features), ("ridge", Ridge(alpha=0.3))])


def cluster_features() -> Pipeline:
    """商品名（飾りの言葉を除いた文字n-gram）とカテゴリを合わせて、長さをそろえる"""
    columns = ColumnTransformer(
        [
            ("title", TfidfVectorizer(analyzer="char_wb", ngram_range=(1, 3), preprocessor=clean_title), "title"),
            ("category", OneHotEncoder(handle_unknown="ignore"), ["category"]),
        ],
        transformer_weights={"title": 1.0, "category": 0.7},
    )
    return Pipeline([("columns", columns), ("normalize", Normalizer())])


def train_price(df: pd.DataFrame) -> dict:
    train, test = train_test_split(df, test_size=0.2, random_state=0)
    model = price_model().fit(train, np.log(train["price"]))
    predicted = np.exp(model.predict(test))
    # 比較用: カテゴリごとの中央値をそのまま答えるだけのやり方
    medians = train.groupby("category")["price"].median()
    baseline = test["category"].map(medians)
    metrics = {
        "test_size": len(test),
        "mae_yen": round(mean_absolute_error(test["price"], predicted)),
        "baseline_mae_yen": round(mean_absolute_error(test["price"], baseline)),
        "median_abs_pct_error": round(float(np.median(np.abs(predicted - test["price"]) / test["price"])) * 100, 1),
    }
    # 本番用は全データで学習し直す
    joblib.dump(price_model().fit(df, np.log(df["price"])), OUT / "price.joblib")
    return metrics


def train_clusters(df: pd.DataFrame) -> dict:
    features = cluster_features()
    X = features.fit_transform(df[["title", "category"]])
    # グループ数は、まとまりの良さ（シルエット係数）で選ぶ。
    # 細かくしすぎると同じグループの出品が見つからずおすすめが出ないので、16までにする
    scores = {}
    for k in range(8, 17, 2):
        labels = KMeans(n_clusters=k, n_init=10, random_state=0).fit_predict(X)
        scores[k] = float(silhouette_score(X, labels, sample_size=1500, random_state=0))
    best_k = max(scores, key=scores.get)
    kmeans = KMeans(n_clusters=best_k, n_init=10, random_state=0).fit(X)
    pipeline = Pipeline([("features", features), ("kmeans", kmeans)])
    joblib.dump(pipeline, OUT / "cluster.joblib")

    # 各グループの代表的な商品名（画面に「◯◯など」と出す用）
    base_names = df["title"].map(clean_title)
    names = {}
    for c in range(best_k):
        top = Counter(base_names[kmeans.labels_ == c]).most_common(3)
        names[c] = "・".join(name for name, _ in top)
    (OUT / "cluster_names.json").write_text(json.dumps(names, ensure_ascii=False, indent=1), encoding="utf-8")
    return {"k": best_k, "silhouette_by_k": {k: round(v, 3) for k, v in scores.items()}, "groups": names}


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    df = pd.read_csv(ROOT / "ml" / "data" / "listings.csv")
    metrics = {"rows": len(df), "price": train_price(df), "clusters": train_clusters(df)}
    (ROOT / "ml" / "metrics.json").write_text(json.dumps(metrics, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(metrics, ensure_ascii=False, indent=1))
