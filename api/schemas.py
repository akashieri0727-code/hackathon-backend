from datetime import datetime, timezone
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, model_validator


def as_utc(value: datetime) -> datetime:
    # DBには UTC をタイムゾーンなしで保存しているので、返すときに UTC だと明示する
    # （明示しないと、ブラウザが日本時間として読んで9時間ずれる）
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value


UTCDatetime = Annotated[datetime, AfterValidator(as_utc)]


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ---- 大学・学部・スポット ----


class UniversityResponse(ORMModel):
    id: int
    name: str
    email_domain: str


class FacultyResponse(ORMModel):
    id: int
    name: str


class SpotResponse(ORMModel):
    id: int
    campus: str
    name: str
    description: str


# ---- ユーザー ----


class ProfileCreate(BaseModel):
    display_name: str = Field(min_length=1, max_length=50)
    university_id: int
    faculty_id: int | None = None
    grade: int | None = Field(default=None, ge=1, le=6)


class ProfileResponse(ORMModel):
    id: int
    email: str
    display_name: str
    university_id: int
    faculty_id: int | None
    grade: int | None


class SellerResponse(ORMModel):
    """他の人に見せるプロフィール（メールアドレスは出さない）"""

    id: int
    display_name: str
    faculty_id: int | None
    grade: int | None


# ---- 商品 ----

Condition = Literal["new", "like_new", "good", "fair", "poor"]


class ItemCreate(BaseModel):
    title: str = Field(min_length=1, max_length=100)
    description: str = Field(default="", max_length=2000)
    category: str = Field(min_length=1, max_length=50)
    item_condition: Condition
    price: int = Field(ge=0, le=1_000_000)
    target_faculty_id: int | None = None
    image_url: str | None = Field(default=None, max_length=500)
    # 購入した物をもう一度出品するとき、元の出品を指定すると引き継ぎ履歴がつながる
    previous_item_id: int | None = None


class ItemResponse(ORMModel):
    id: int
    seller_id: int
    target_faculty_id: int | None
    title: str
    description: str
    category: str
    item_condition: str
    price: int
    predicted_price: int | None
    image_url: str | None
    status: str
    created_at: UTCDatetime


class HistoryEntry(BaseModel):
    """引き継ぎ履歴の1件（前の持ち主の学部・学年と出品時期）"""

    item_id: int
    seller_faculty_id: int | None
    seller_grade: int | None
    created_at: UTCDatetime


class ItemDetail(ItemResponse):
    seller: SellerResponse
    history: list[HistoryEntry]
    # 教師なし学習で分けたグループの名前
    group_name: str | None = None


# ---- セット ----


class BundleCreate(BaseModel):
    title: str = Field(min_length=1, max_length=100)
    description: str = Field(default="", max_length=2000)
    price: int = Field(ge=0, le=1_000_000)
    target_faculty_id: int | None = None
    item_ids: list[int] = Field(min_length=2, max_length=20)


class BundleResponse(ORMModel):
    id: int
    seller_id: int
    target_faculty_id: int | None
    title: str
    description: str
    price: int
    status: str
    created_at: UTCDatetime


class BundleDetail(BundleResponse):
    items: list[ItemResponse]
    # 単品の価格の合計（セットでどれだけお得かを見せる）
    items_total: int


# ---- 取引 ----


class OrderCreate(BaseModel):
    item_id: int | None = None
    bundle_id: int | None = None
    spot_id: int
    handover_at: datetime

    @model_validator(mode="after")
    def exactly_one_target(self):
        if (self.item_id is None) == (self.bundle_id is None):
            raise ValueError("item_id と bundle_id のどちらか一方を指定してください")
        return self


class OrderUpdate(BaseModel):
    status: Literal["completed", "cancelled"]


class OrderResponse(ORMModel):
    id: int
    buyer_id: int
    seller_id: int
    item_id: int | None
    bundle_id: int | None
    price: int
    spot_id: int
    handover_at: UTCDatetime
    status: str
    completed_at: UTCDatetime | None
    created_at: UTCDatetime


# ---- キャンパス図鑑 ----


class CampusMapSpot(SpotResponse):
    completed: bool
    # 最初にこの場所で受け渡しを完了した日時
    first_completed_at: UTCDatetime | None


class CampusMapResponse(BaseModel):
    spots: list[CampusMapSpot]
    completed_count: int
    total_count: int
    completion_rate: float


# ---- AI（機械学習・Gemini） ----


class PriceEstimateRequest(BaseModel):
    title: str = Field(min_length=1, max_length=100)
    category: str = Field(min_length=1, max_length=50)
    item_condition: Condition


class PriceEstimateResponse(BaseModel):
    predicted_price: int
    # 教師なし学習で分けたグループ（例: 「電気ケトル・電子レンジ・炊飯器」）
    group_name: str | None


class DescriptionRequest(PriceEstimateRequest):
    target_faculty_id: int | None = None


class DescriptionResponse(BaseModel):
    description: str


class Recommendation(BaseModel):
    item: ItemResponse
    reason: str
