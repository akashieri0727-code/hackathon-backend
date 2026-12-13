"""学習済みモデル（ml/train.py で作成）を使う

- 価格の目安: 教師あり学習（Ridge回帰）
- 商品のグループ分けと似ている度合い: 教師なし学習（文字n-gram＋KMeans）
"""

import json
from functools import cache
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

MODELS = Path(__file__).parent / "ml_models"


@cache
def _price_model():
    return joblib.load(MODELS / "price.joblib")


@cache
def _cluster_model():
    return joblib.load(MODELS / "cluster.joblib")


@cache
def _group_names() -> dict[int, str]:
    names = json.loads((MODELS / "cluster_names.json").read_text(encoding="utf-8"))
    return {int(k): v for k, v in names.items()}


def predict_price(title: str, category: str, item_condition: str) -> int:
    """100円単位に丸めた価格の目安"""
    frame = pd.DataFrame([{"title": title, "category": category, "item_condition": item_condition}])
    price = float(np.exp(_price_model().predict(frame)[0]))
    return max(100, round(price / 100) * 100)


def _frame(items: list[tuple[str, str]]) -> pd.DataFrame:
    return pd.DataFrame([{"title": title, "category": category} for title, category in items])


def assign_clusters(items: list[tuple[str, str]]) -> list[int]:
    """(商品名, カテゴリ) ごとのグループ番号"""
    if not items:
        return []
    return [int(c) for c in _cluster_model().predict(_frame(items))]


def group_name(cluster_id: int | None) -> str | None:
    return None if cluster_id is None else _group_names().get(cluster_id)


def similarity(targets: list[tuple[str, str]], candidates: list[tuple[str, str]]) -> np.ndarray:
    """targets × candidates のコサイン類似度（特徴は長さ1にそろえてあるので内積でよい）"""
    if not targets or not candidates:
        return np.zeros((len(targets), len(candidates)))
    features = _cluster_model().named_steps["features"]
    a = features.transform(_frame(targets))
    b = features.transform(_frame(candidates))
    return (a @ b.T).toarray()
