"""起動引数と環境変数を確認し、ゲーム単位で収集を実行する。"""

import argparse
import os

from google.cloud.firestore_v1 import Client

from collector.pipeline import GAMES, collect, log


def main() -> None:
    parser = argparse.ArgumentParser(description="公式Xから重要なお知らせを収集（API従量課金）")
    parser.add_argument("--game", choices=GAMES, help="省略時は全ゲーム")
    parser.add_argument(
        "--days", type=int, choices=range(1, 8), help="既定は前回成功日から、初回3日"
    )
    parser.add_argument("--save", action="store_true", help="Firestoreに新着と実行履歴を保存")
    args = parser.parse_args()
    for key in ("X_BEARER_TOKEN", "OPENAI_API_KEY"):
        if not os.getenv(key, "").strip():
            parser.error(f"{key} が未設定です")
    db = None
    if args.save:
        emulator = os.getenv("FIRESTORE_EMULATOR_HOST")
        project = os.getenv("GOOGLE_CLOUD_PROJECT") or ("demo-gamecompass" if emulator else None)
        if not project:
            parser.error("保存先の GOOGLE_CLOUD_PROJECT を設定してください")
        db = Client(project=project)
        log(severity="INFO", message="firestore_target", project=project, emulator=bool(emulator))
    games = [args.game] if args.game else list(GAMES)
    try:
        # 一部のゲームで失敗しても残りを処理し、最後に終了コードで失敗を知らせる。
        results = [collect(game, args.days, db) for game in games]
    finally:
        if db is not None:
            db.close()
    if not all(results):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
