"""ゲーム単位で収集、過去のお知らせとの照合、新着保存を行う。"""

import json
import os
from dataclasses import asdict
from datetime import datetime, timedelta
from uuid import uuid4

import httpx
from google.cloud.firestore_v1 import Client

from collector.collection_period import JST, calculate_collection_period
from collector.models import CollectionRun, CollectionStatus, Game, Notice, SourceType
from collector.repositories.collection_repository import CollectionRepository
from collector.repositories.game_repository import GameRepository
from collector.selection import MODEL, select_posts
from collector.usage import Usage
from collector.x_posts import fetch_posts

# ローカル確認と初回のゲーム登録に使用する公式アカウント。
GAMES = {
    "blue-archive": ("ブルーアーカイブ", "ブルアカ", "Blue_ArchiveJP"),
    "nikke": ("勝利の女神：NIKKE", "NIKKE", "NIKKE_japan"),
    "trickcal": ("トリッカル もちもちほっぺ大作戦", "トリッカル", "trickcal_jp"),
}


def log(**fields: object) -> None:
    # Cloud Logging で項目ごとに検索できるよう、1件ずつ1行の JSON で出力する。
    print(json.dumps(fields, ensure_ascii=False), flush=True)


def default_game(game_id: str) -> Game:
    name, display_name, account = GAMES[game_id]
    return Game.model_validate(
        {
            "game_id": game_id,
            "name": name,
            "display_name": display_name,
            "enabled": True,
            "sources": [{"type": "X", "url": f"https://x.com/{account}"}],
        }
    )


def collect(game: str, days: int | None, db: Client | None = None) -> bool:
    usage = Usage()
    repo = CollectionRepository(db) if db is not None else None
    run_id = uuid4().hex
    started = datetime.now(JST).replace(microsecond=0)
    context = {"game": game, "run_id": run_id, "save": db is not None}
    stage = "prepare"
    running = False
    try:
        config = default_game(game)
        if db is not None:
            config = GameRepository(db).get_or_create(config)
        if not config.enabled:
            log(severity="INFO", message="game_disabled", **context)
            return True
        account = GAMES[game][2]
        profile = f"https://x.com/{account}"
        if not any(
            s.type == SourceType.X and str(s.url).rstrip("/").lower() == profile.lower()
            for s in config.sources
        ):
            raise ValueError("公式Xの登録情報が一致しません")

        # 明示した日数を優先。通常は前回成功日の午前0時から再取得する。
        last = repo.get_latest_successful_run(game) if repo else None
        if days:
            start = started - timedelta(days=days)
        else:
            period = calculate_collection_period(started, last.target_end_at if last else None)
            start = period.target_start_at
        if start < started - timedelta(days=7):
            log(severity="WARNING", message="x_history_limited_to_7_days", **context)
            start = started - timedelta(days=7)
        if repo:
            repo.create_run(
                CollectionRun(
                    game_id=game,
                    run_id=run_id,
                    started_at=started,
                    target_start_at=start,
                    target_end_at=started,
                    status=CollectionStatus.RUNNING,
                )
            )
            running = True

        stage = "x"
        headers = {"Authorization": f"Bearer {os.environ['X_BEARER_TOKEN']}"}
        with httpx.Client(headers=headers, timeout=30) as client:
            posts = fetch_posts(client, account, start, usage)

        # 全履歴の同一リンクを先に除き、別リンクの同一発表は前回の見出しと比較する。
        stage = "deduplicate"
        urls = {p.id: f"{profile}/status/{p.id}" for p in posts}
        known = repo.find_by_urls(game, urls.values()) if repo else {}
        candidates = [p for p in posts if urls[p.id] not in known]
        # 前回が新着0件でも、今回再取得した掲載済みの話題は比較対象に残す。
        history = dict(known)
        if repo and last and candidates:
            for previous in repo.list_run_notices(last):
                history[str(previous.source_url)] = previous
        stage = "openai"
        selected = select_posts(candidates, usage, list(history.values()))

        # Xの投稿IDはアカウント名が変わっても同じ。並行実行時も同じ保存先になる。
        stage = "save"
        collected = datetime.now(JST)
        notices = [
            Notice.model_validate(
                {
                    "notice_id": f"{game}_x_{post.id}",
                    "game_id": game,
                    "collection_run_id": run_id,
                    "published_date": post.published.strftime("%Y/%m/%d"),
                    "published_time": post.published.strftime("%H:%M:%S"),
                    "title": title,
                    "source_url": urls[post.id],
                    "collected_at": collected,
                }
            )
            for post, title in selected
        ]
        saved = None
        if repo:
            saved = repo.complete_run(game, run_id, notices, finished_at=datetime.now(JST))
            running = False
    except Exception as exc:
        # 例外本文には認証情報が含まれる可能性があるため、工程と例外名だけを保存する。
        status = getattr(exc, "status_code", None)
        if isinstance(exc, httpx.HTTPStatusError):
            status = exc.response.status_code
        if repo and running:
            try:
                repo.fail_run(
                    game,
                    run_id,
                    finished_at=datetime.now(JST),
                    error_message=f"{stage}: {type(exc).__name__}",
                )
            except Exception as failure:
                log(
                    severity="ERROR",
                    message="failure_record_failed",
                    error=type(failure).__name__,
                    **context,
                )
        log(
            severity="ERROR",
            message="collection_failed",
            stage=stage,
            error=type(exc).__name__,
            http_status=status,
            **context,
            **asdict(usage),
            **usage.costs(),
        )
        return False

    for notice in notices:
        log(
            severity="INFO",
            message="notice",
            published_date=notice.published_date,
            published_time=notice.published_time,
            title=notice.title,
            source_url=str(notice.source_url),
            **context,
        )
    log(
        severity="INFO",
        message="collection_summary",
        target_start_at=start.isoformat(),
        target_end_at=started.isoformat(),
        model=MODEL,
        unique_posts=len(posts),
        duplicate_urls=len(known),
        comparison_notices=len(history),
        selected=len(notices),
        saved=saved,
        **context,
        **asdict(usage),
        **usage.costs(),
    )
    return True
