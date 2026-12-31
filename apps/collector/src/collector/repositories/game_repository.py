"""Firestore に登録されたゲーム情報を取得する。"""

from google.api_core.exceptions import AlreadyExists
from google.cloud.firestore_v1 import Client, DocumentSnapshot, FieldFilter
from pydantic import TypeAdapter

from collector.models import DocumentId, Game

_game_id = TypeAdapter(DocumentId)


def _to_game(snapshot: DocumentSnapshot) -> Game:
    """ドキュメント ID をゲーム ID としてモデルに復元する。"""
    data = snapshot.to_dict()
    if data is None:
        raise ValueError("ゲーム情報が存在しません")
    if data.get("game_id", snapshot.id) != snapshot.id:
        raise ValueError("ゲーム ID がドキュメント ID と一致しません")
    return Game.model_validate({**data, "game_id": snapshot.id})


class GameRepository:
    def __init__(self, client: Client) -> None:
        self._games = client.collection("games")

    def get_or_create(self, default: Game) -> Game:
        """初回だけゲームを登録する。既存の無効設定や収集元は上書きしない。"""
        current = self.get_game(default.game_id)
        if current is not None:
            return current
        ref = self._games.document(default.game_id)
        try:
            ref.create(default.model_dump(mode="json"))
        except AlreadyExists:
            return _to_game(ref.get())
        return default

    def list_enabled_games(self) -> list[Game]:
        """収集対象のゲームのみを取得する。"""
        query = self._games.where(filter=FieldFilter("enabled", "==", True))
        return [_to_game(snapshot) for snapshot in query.stream()]

    def get_game(self, game_id: str) -> Game | None:
        """有効・無効を問わず指定したゲームを取得する。"""
        snapshot = self._games.document(_game_id.validate_python(game_id)).get()
        return _to_game(snapshot) if snapshot.exists else None
