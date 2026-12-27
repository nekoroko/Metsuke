# settings_store.py — 設定DBの読み取り専用アクセス
#
# config.py / tools.py / sandbox.py は、いずれも設定を読むだけで書き込まない。
# これらが db.py を import すると、import時に init_db() の副作用が走るうえ、
# agent-project 側（graph.py 経由）が agent-studio 側のDB実装に依存してしまう。
#
# そのため各ファイルが個別に sqlite を直接読む実装を持っていたが、
# 同じ関数が3箇所に複製される形になっていたため、ここへ集約する。
# 書き込みを伴う操作は従来どおり db.py 側にある。

import sqlite3
import os

from paths import DB_PATH


def read_settings() -> dict:
    """設定DBの settings テーブルを dict として読む。失敗時は空dict。"""
    try:
        if not os.path.exists(DB_PATH):
            return {}
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        rows = conn.execute("SELECT key, value FROM settings").fetchall()
        conn.close()
        return {r["key"]: r["value"] for r in rows}
    except Exception:
        return {}


# 検索プロバイダに「使わない」を選んだときの値
SEARCH_OFF = "off"


def web_access_enabled() -> bool:
    """
    エージェントに Web 検索・ページ取得を使わせてよいか。

    read_settings は失敗すると空を返すので、それで判定すると「DBが一時的に
    読めないだけで検索が動く」ことになる。止める設定は、読めないときは止まる側に倒す。
    """
    if not os.path.exists(DB_PATH):
        return True               # まだ何も設定していない
    try:
        conn = sqlite3.connect(DB_PATH)
        try:
            row = conn.execute(
                "SELECT value FROM settings WHERE key = 'search_provider'"
            ).fetchone()
        finally:
            conn.close()
    except sqlite3.Error:
        return False
    return not row or row[0] != SEARCH_OFF


def read_llm_profiles() -> list[dict]:
    """LLMプロファイルを作成順に読む。失敗時は空リスト。

    書き込みは db.py 側。ここは config.py / llm_profiles.py から
    init_db() の副作用なしに読むための経路。
    """
    try:
        if not os.path.exists(DB_PATH):
            return []
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            "SELECT * FROM llm_profiles ORDER BY created_at, id"
        ).fetchall()
        conn.close()
        return [dict(r) for r in rows]
    except Exception:
        return []


def read_llm_profile(profile_id: str) -> dict | None:
    """IDで1件読む。見つからなければ None。"""
    if not profile_id:
        return None
    for p in read_llm_profiles():
        if p["id"] == profile_id:
            return p
    return None
