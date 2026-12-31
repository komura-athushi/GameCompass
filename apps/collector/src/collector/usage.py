"""Xの投稿取得件数とOpenAIのトークン使用量から、ゲームごとの料金を米ドルで見積もる。"""

from dataclasses import dataclass


@dataclass
class Usage:
    posts_read: int = 0
    input_tokens: int = 0
    cached_tokens: int = 0
    cache_write_tokens: int = 0
    output_tokens: int = 0

    def costs(self) -> dict[str, float]:
        # X の同日再取得割引は考慮しない。GPT-6 Luna 標準料金、キャッシュは30分。
        x = self.posts_read * 0.005
        # キャッシュの読み書きには別の単価を適用するため、通常の入力分から差し引く。
        regular = self.input_tokens - self.cached_tokens - self.cache_write_tokens
        long = self.input_tokens > 272_000
        ai = (
            (regular * 0.10 + self.cached_tokens * 0.01 + self.cache_write_tokens * 0.125)
            * (2 if long else 1)
            + self.output_tokens * 0.50 * (1.5 if long else 1)
        ) / 1_000_000
        return {
            "x_usd": round(x, 6),
            "openai_usd": round(ai, 9),
            "estimated_usd": round(x + ai, 9),
        }
