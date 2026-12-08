"""大学・学部・受け渡しスポットの初期データ。

起動時に universities が空なら入れる。スポットは実在の場所だが、説明文はこのアプリ用に書いたもの。
"""

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from api.models import Faculty, Spot, University

UNIVERSITIES = [
    {
        "name": "東京大学",
        "email_domain": "u-tokyo.ac.jp",
        "faculties": [
            "教養学部（前期課程）",
            "法学部",
            "医学部",
            "工学部",
            "文学部",
            "理学部",
            "農学部",
            "経済学部",
            "教養学部（後期課程）",
            "教育学部",
            "薬学部",
        ],
        "spots": [
            ("駒場", "正門", "駒場東大前駅を出てすぐ。待ち合わせの定番"),
            ("駒場", "1号館 時計台前", "駒場のシンボル。授業の合間に"),
            ("駒場", "駒場図書館前", "試験前は人が多いので時間に余裕を"),
            ("駒場", "21KOMCEE 前", "ガラス張りの新しい講義棟"),
            ("駒場", "生協 購買部前", "教科書もここで買える"),
            ("駒場", "コミュニケーション・プラザ", "食堂と購買が集まる場所"),
            ("本郷", "赤門", "本郷三丁目駅から近い"),
            ("本郷", "正門", "銀杏並木の入口"),
            ("本郷", "安田講堂前", "本郷のシンボル"),
            ("本郷", "総合図書館前", "広場にベンチがある"),
            ("本郷", "三四郎池", "木陰が多い静かな場所"),
            ("本郷", "中央食堂前", "安田講堂前広場の地下"),
            ("本郷", "工学部2号館前", "工学部の学生が集まる"),
            ("本郷", "農学部正門", "弥生キャンパス側。東大前駅から近い"),
            ("柏", "柏図書館前", "柏の葉キャンパス駅からバス"),
        ],
    },
]


async def seed(db: AsyncSession) -> None:
    if await db.scalar(select(func.count()).select_from(University)):
        return

    for data in UNIVERSITIES:
        university = University(name=data["name"], email_domain=data["email_domain"])
        db.add(university)
        await db.flush()  # university.id を確定させる
        db.add_all(Faculty(university_id=university.id, name=name) for name in data["faculties"])
        db.add_all(
            Spot(university_id=university.id, campus=campus, name=name, description=description)
            for campus, name, description in data["spots"]
        )
    await db.commit()
