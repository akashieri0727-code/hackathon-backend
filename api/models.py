from datetime import datetime, timezone

from sqlalchemy import DateTime, Enum, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from api.database import Base


def utcnow() -> datetime:
    # MySQL の DATETIME はタイムゾーンを持たないので、UTC のまま保存する
    return datetime.now(timezone.utc).replace(tzinfo=None)


class University(Base):
    __tablename__ = "universities"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(100), unique=True)
    # 大学メールのドメイン（例: u-tokyo.ac.jp）。サブドメインも同じ大学として扱う
    email_domain: Mapped[str] = mapped_column(String(100))


class Faculty(Base):
    __tablename__ = "faculties"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    university_id: Mapped[int] = mapped_column(ForeignKey("universities.id"))
    name: Mapped[str] = mapped_column(String(100))


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    firebase_uid: Mapped[str] = mapped_column(String(128), unique=True)
    email: Mapped[str] = mapped_column(String(255))
    display_name: Mapped[str] = mapped_column(String(50))
    university_id: Mapped[int] = mapped_column(ForeignKey("universities.id"))
    faculty_id: Mapped[int | None] = mapped_column(ForeignKey("faculties.id"))
    grade: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class Spot(Base):
    """受け渡しスポット（例: 本郷・総合図書館前）"""

    __tablename__ = "spots"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    university_id: Mapped[int] = mapped_column(ForeignKey("universities.id"))
    campus: Mapped[str] = mapped_column(String(50))
    name: Mapped[str] = mapped_column(String(100))
    description: Mapped[str] = mapped_column(String(255), default="")


SALE_STATUSES = ("on_sale", "sold")


class Item(Base):
    __tablename__ = "items"
    __table_args__ = (
        Index("ix_items_univ_status_created", "university_id", "status", "created_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    seller_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    university_id: Mapped[int] = mapped_column(ForeignKey("universities.id"))
    target_faculty_id: Mapped[int | None] = mapped_column(ForeignKey("faculties.id"))
    title: Mapped[str] = mapped_column(String(100))
    description: Mapped[str] = mapped_column(Text, default="")
    category: Mapped[str] = mapped_column(String(50))
    item_condition: Mapped[str] = mapped_column(String(20))
    price: Mapped[int] = mapped_column(Integer)
    predicted_price: Mapped[int | None] = mapped_column(Integer)
    image_url: Mapped[str | None] = mapped_column(String(500))
    cluster_id: Mapped[int | None] = mapped_column(Integer)
    # 引き継ぎ履歴: 前の持ち主のときの出品
    previous_item_id: Mapped[int | None] = mapped_column(ForeignKey("items.id"))
    status: Mapped[str] = mapped_column(Enum(*SALE_STATUSES, name="item_status"), default="on_sale")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class Bundle(Base):
    """セット出品（例: 理系1年生セット）"""

    __tablename__ = "bundles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    seller_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    university_id: Mapped[int] = mapped_column(ForeignKey("universities.id"))
    target_faculty_id: Mapped[int | None] = mapped_column(ForeignKey("faculties.id"))
    title: Mapped[str] = mapped_column(String(100))
    description: Mapped[str] = mapped_column(Text, default="")
    price: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(Enum(*SALE_STATUSES, name="bundle_status"), default="on_sale")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class BundleItem(Base):
    __tablename__ = "bundle_items"

    bundle_id: Mapped[int] = mapped_column(ForeignKey("bundles.id"), primary_key=True)
    item_id: Mapped[int] = mapped_column(ForeignKey("items.id"), primary_key=True)


ORDER_STATUSES = ("reserved", "completed", "cancelled")


class Order(Base):
    __tablename__ = "orders"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    buyer_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    # キャンパス図鑑の集計と権限の確認を簡単にするため、売り手も持っておく
    seller_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    # item_id と bundle_id はどちらか一方だけ入る
    item_id: Mapped[int | None] = mapped_column(ForeignKey("items.id"))
    bundle_id: Mapped[int | None] = mapped_column(ForeignKey("bundles.id"))
    price: Mapped[int] = mapped_column(Integer)
    spot_id: Mapped[int] = mapped_column(ForeignKey("spots.id"))
    handover_at: Mapped[datetime] = mapped_column(DateTime)
    status: Mapped[str] = mapped_column(Enum(*ORDER_STATUSES, name="order_status"), default="reserved")
    completed_at: Mapped[datetime | None] = mapped_column(DateTime)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
