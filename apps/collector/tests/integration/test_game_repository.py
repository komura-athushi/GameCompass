"""ゲーム情報の読み取りを Firestore Emulator で検証する。"""

import pytest
from google.cloud.firestore_v1 import Client
from pydantic import ValidationError

from collector.models import Game
from collector.repositories.game_repository import GameRepository

GAME = {
    "name": "勝利の女神：NIKKE",
    "display_name": "NIKKE",
    "enabled": True,
    "sources": [
        {"type": "WEBSITE", "url": "https://nikke-jp.com/"},
        {"type": "X", "url": "https://x.com/NIKKE_japan"},
    ],
}


def test_list_enabled_games_filters_disabled_games(firestore_client: Client) -> None:
    games = firestore_client.collection("games")
    games.document("nikke").set(GAME)
    games.document("disabled").set({**GAME, "enabled": False})

    result = GameRepository(firestore_client).list_enabled_games()

    assert result == [Game.model_validate({**GAME, "game_id": "nikke"})]


def test_list_enabled_games_returns_empty_list(firestore_client: Client) -> None:
    assert GameRepository(firestore_client).list_enabled_games() == []


def test_get_game_includes_disabled_game(firestore_client: Client) -> None:
    data = {**GAME, "game_id": "nikke", "enabled": False}
    firestore_client.collection("games").document("nikke").set(data)

    assert GameRepository(firestore_client).get_game("nikke") == Game.model_validate(data)


def test_get_game_returns_none_when_missing(firestore_client: Client) -> None:
    assert GameRepository(firestore_client).get_game("nikke") is None


def test_get_game_rejects_conflicting_id(firestore_client: Client) -> None:
    firestore_client.collection("games").document("nikke").set({**GAME, "game_id": "other"})

    with pytest.raises(ValueError, match="一致しません"):
        GameRepository(firestore_client).get_game("nikke")


def test_get_game_rejects_nested_path(firestore_client: Client) -> None:
    with pytest.raises(ValidationError):
        GameRepository(firestore_client).get_game("nikke/collection_runs/run-1")
