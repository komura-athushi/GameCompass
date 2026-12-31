"""公式アカウントの投稿をX APIで検索し、返信とリポストを除いて新しい順に返す。"""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import httpx

from collector.collection_period import JST
from collector.usage import Usage


@dataclass(frozen=True)
class Post:
    id: str
    published: datetime
    text: str


def fetch_posts(
    client: httpx.Client,
    account: str,
    start_at: datetime,
    usage: Usage,
) -> list[Post]:
    # 7日指定時は通信中に検索可能範囲を超えないよう API の既定の開始時刻を使う。
    params = {
        "query": f"from:{account} -is:retweet -is:reply",
        "tweet.fields": "created_at,note_tweet",
        "max_results": "100",
        "sort_order": "recency",
    }
    if start_at > datetime.now(UTC) - timedelta(days=7):
        params["start_time"] = start_at.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")

    posts: dict[str, Post] = {}
    seen: set[str] = set()
    while True:
        response = client.get("https://api.x.com/2/tweets/search/recent", params=params)
        response.raise_for_status()
        page = response.json()
        rows = page.get("data", [])
        # 料金の見積もりには、投稿IDで重複を除く前の取得件数を使う。
        usage.posts_read += len(rows)
        if page.get("errors") or page["meta"]["result_count"] != len(rows):
            raise ValueError("X API の取得結果が不完全です")
        for row in rows:
            post_id = row["id"]
            published = datetime.fromisoformat(row["created_at"])
            if not post_id.isdecimal() or published.tzinfo is None:
                raise ValueError("X の投稿IDまたは公開日時が不正です")
            # 長文投稿では、短縮された本文よりも全文を優先する。
            text = (row.get("note_tweet") or {}).get("text") or row["text"]
            posts[post_id] = Post(post_id, published.astimezone(JST), text)
        token = page["meta"].get("next_token")
        if not token:
            return sorted(posts.values(), key=lambda p: p.published, reverse=True)
        if token in seen:
            raise ValueError("X のページ取得が進みません")
        seen.add(token)
        params["next_token"] = token
