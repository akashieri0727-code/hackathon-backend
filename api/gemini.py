"""Gemini（Vertex AI 経由）で出品の説明文を下書きする

Cloud Run のサービスアカウントの権限で呼ぶので、APIキーは使わない。
"""

import logging
import os
from functools import cache

from google import genai
from google.genai import types

logger = logging.getLogger(__name__)

# 環境変数 GEMINI_MODEL で上書きできる。使えないモデルなら次を試す
FALLBACK_MODELS = ["gemini-2.5-flash", "gemini-2.5-flash-lite", "gemini-2.0-flash"]


class GeminiUnavailable(Exception):
    """reason は画面に出してよい短い理由（例: 403 PERMISSION_DENIED）"""

    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


def short_reason(error: Exception) -> str:
    code, status = getattr(error, "code", None), getattr(error, "status", None)
    return " ".join(str(x) for x in (code, status) if x) or type(error).__name__


@cache
def _client() -> genai.Client:
    project = os.getenv("GOOGLE_CLOUD_PROJECT") or os.getenv("FIREBASE_PROJECT_ID")
    location = os.getenv("GOOGLE_CLOUD_LOCATION", "us-central1")
    return genai.Client(vertexai=True, project=project, location=location)


def build_prompt(title: str, category: str, condition: str, faculty: str | None) -> str:
    target = f"{faculty}の後輩" if faculty else "後輩（学部は問わない）"
    return (
        "あなたは大学内のフリマアプリ「ひきつぎ」で、卒業・進級する先輩が後輩に物を譲るときの"
        "出品説明文を下書きします。\n"
        f"商品名: {title}\nカテゴリ: {category}\n状態: {condition}\n譲りたい相手: {target}\n\n"
        "条件:\n"
        "- 120〜200字の日本語。です・ます調で、親しみやすく丁寧に\n"
        "- どんな授業や生活の場面で役立つかを1つ具体的に書く\n"
        "- 分からないこと（購入時期や付属品など）は「〇〇」と空欄にし、作り話をしない\n"
        "- 受け渡しはキャンパス内で手渡し、支払いは受け渡し時、と最後に一言添える\n"
        "- 説明文だけを出力する（見出しや前置きは不要）"
    )


async def draft_description(title: str, category: str, condition: str, faculty: str | None) -> str:
    models = [m for m in [os.getenv("GEMINI_MODEL"), *FALLBACK_MODELS] if m]
    prompt = build_prompt(title, category, condition, faculty)
    last_error: Exception | None = None
    for model in models:
        try:
            response = await _client().aio.models.generate_content(
                model=model,
                contents=prompt,
                config=types.GenerateContentConfig(temperature=0.7, max_output_tokens=2048),
            )
            if response.text:
                return response.text.strip()
        except Exception as error:  # モデルが無い・権限が無いなど。次のモデルを試す
            logger.warning("Gemini %s failed: %s", model, error)
            last_error = error
    raise GeminiUnavailable(short_reason(last_error) if last_error else "empty response")
