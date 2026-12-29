"""Firestore Emulator を使用する結合テストの共通設定。"""

import os
from collections.abc import Iterator
from uuid import uuid4

import pytest
from google.cloud.firestore_v1 import Client


@pytest.fixture
def firestore_client() -> Iterator[Client]:
    """テストごとにエミュレータ内の独立したプロジェクトを使用する。"""
    host = os.getenv("FIRESTORE_EMULATOR_HOST")
    if not host:
        pytest.skip("Firestore Emulator の接続先が未設定です")
    if host != "127.0.0.1:8080":
        pytest.fail(f"想定外の Firestore Emulator 接続先です: {host}")

    client = Client(project=f"demo-gc-{uuid4().hex[:20]}")
    try:
        yield client
    finally:
        client.close()
