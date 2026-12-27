# tools.py — エージェントが使うツール群
import os
import re
import json
import sqlite3
import urllib.error
import urllib.request
import urllib.parse
from html.parser import HTMLParser
from paths import DB_PATH as AGENT_STUDIO_DB  # db.py（UI側）と同一のDBを指す
from sandbox import HOST_WORKSPACE, WORKSPACE, _host_path
from settings_store import read_settings as _read_settings, web_access_enabled


def _workspace_path(path: str) -> str:
    """
    エージェントが指定したパスを、ホスト側の実パスにする。作業ディレクトリの外なら ValueError。

    read_file / write_file / list_directory はコンテナの外で動く。以前は絶対パスを
    そのまま開いていたため、このマシンのどのファイルにも届いた。読んだ中身は
    LLM が組み立てる検索語や URL に混ざりうるので、触れる範囲をここで絞る。

    プロンプトではコンテナ内のパス（/tmp/agent_workspace）を案内しているので、
    METSUKE_WORKSPACE で場所を変えている場合は読み替える。".." とシンボリックリンクは
    解いてから判定する（リンクはコンテナの中からでも作れる）。
    """
    root = _host_path(HOST_WORKSPACE)
    path = (path or "").strip()
    if path == WORKSPACE or path.startswith(WORKSPACE + "/"):
        path = path[len(WORKSPACE):].lstrip("/")
    full = os.path.realpath(os.path.join(root, path))
    if full != root and not full.startswith(root.rstrip("/") + "/"):
        raise ValueError(f"作業ディレクトリ（{WORKSPACE}）の外にはアクセスできません: {path}")
    return full


def read_file(path: str) -> str:
    """作業ディレクトリのファイルを読む"""
    try:
        with open(_workspace_path(path), "r", encoding="utf-8") as f:
            return f.read()
    except Exception as e:
        return f"エラー: {e}"


def write_file(arg: str) -> str:
    """作業ディレクトリのファイルに書き込む。argは 'path|content' 形式"""
    try:
        if "|" not in arg:
            return "エラー: write_fileの引数は 'path|content' 形式です"
        path, content = arg.split("|", 1)
        path = path.strip()
        full = _workspace_path(path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w", encoding="utf-8") as f:
            f.write(content)
        return f"書き込み成功: {path} ({len(content)}文字)"
    except Exception as e:
        return f"エラー: {e}"


def list_directory(path: str = "") -> str:
    """作業ディレクトリの中の一覧を返す"""
    try:
        full_path = _workspace_path(path)
        if not os.path.exists(full_path):
            return f"パスが存在しません: {path or WORKSPACE}"
        entries = []
        for name in sorted(os.listdir(full_path)):
            full = os.path.join(full_path, name)
            if os.path.isdir(full):
                entries.append(f"[DIR] {name}")
            else:
                # リンク先は見ない（作業ディレクトリの外や、切れたリンクのことがある）
                size = os.lstat(full).st_size
                entries.append(f"[FILE] {name} ({size} bytes)")
        return "\n".join(entries) if entries else "(空のディレクトリ)"
    except Exception as e:
        return f"エラー: {e}"


def run_shell(command: str) -> str:
    """
    シェルコマンドをサンドボックス内で実行する。

    以前はホスト上で直接実行しており、エージェントは generate_code の
    Podman隔離を run_shell で回避できてしまっていた。全実行経路の
    サンドボックス化に伴い、ここも通す。

    エージェントが実行時に組み立てるコマンドはレビューを経ていないため、
    通信は遮断する（PROFILE_AGENT_SHELL）。
    """
    from sandbox import execute_shell_in_sandbox, PROFILE_AGENT_SHELL

    result = execute_shell_in_sandbox(command, **PROFILE_AGENT_SHELL)
    output = result["stdout"]
    if result["stderr"]:
        output += f"\n[stderr]\n{result['stderr']}"
    return output[:2000] if output.strip() else "(出力なし)"


# 設定で Web を使わないようにしているときの返り値
WEB_DISABLED = ("エラー: 設定でWeb検索・ページ取得を使わないようにしています。"
                "作業ディレクトリのファイルと、すでに分かっていることだけで進めてください。")

# 設定（検索プロバイダ「使わない」）で止まるツール
WEB_TOOLS = ("web_search", "suggest_keywords", "fetch_url")


class _TextExtractor(HTMLParser):
    """HTMLから本文テキストだけを取り出す"""

    SKIP = {"script", "style", "noscript", "head", "svg"}
    BREAK = {"p", "div", "br", "li", "tr", "h1", "h2", "h3", "h4", "section", "article"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.buf = []
        self._skip_depth = 0

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self._skip_depth += 1
        elif tag in self.BREAK:
            self.buf.append("\n")

    def handle_endtag(self, tag):
        if tag in self.SKIP and self._skip_depth:
            self._skip_depth -= 1

    def handle_data(self, data):
        if not self._skip_depth:
            self.buf.append(data)


def html_to_text(html: str) -> str:
    """
    HTMLをテキストへ変換する。

    beautifulsoup4 はサンドボックスイメージ側にしか無く、ホストでは使えないため
    標準ライブラリの html.parser を使う。script/style の中身は捨てる
    （JS内の文字列が本文の数値と混ざると、数値照合の母集団が汚れるため）。
    """
    parser = _TextExtractor()
    try:
        parser.feed(html)
    except Exception:
        return html
    text = "".join(parser.buf)
    text = re.sub(r"[ \t　]{2,}", " ", text)
    return re.sub(r"\n{2,}", "\n", text).strip()


FETCH_MAX_CHARS = 8000


# 取得するバイト数の上限。PDF は本文より大きいので、文字数とは別に持つ
FETCH_MAX_BYTES = 20 * 1024 * 1024

# PDF から読むページ数の上限。統計の概況は最初の数ページに要点がある
PDF_MAX_PAGES = 30


def looks_binary(text: str) -> bool:
    """デコードできない文字や制御文字が多ければ、テキストではない。"""
    head = text[:4000]
    if not head:
        return False
    bad = sum(1 for ch in head if ch == "\ufffd" or (ord(ch) < 32 and ch not in "\n\r\t"))
    return bad / len(head) > 0.05


_CHARSET_RE = re.compile(rb"""charset\s*=\s*["']?([A-Za-z0-9_\-]+)""", re.IGNORECASE)


def decode_body(body: bytes, content_type: str = "") -> str:
    """
    文字コードを決めて文字列にする。

    以前は常に UTF-8 として読んでいた。官公庁などには Shift_JIS や EUC-JP の
    ページが残っており、そのまま読むと文字化けして本文が読めない。
    ヘッダー → HTML の meta → UTF-8 → cp932 / EUC-JP の順に試す。
    """
    candidates = []
    for src in (content_type.encode("latin-1", "ignore"), body[:4096]):
        m = _CHARSET_RE.search(src or b"")
        if m:
            candidates.append(m.group(1).decode("ascii", "ignore").lower())
    candidates += ["utf-8", "cp932", "euc-jp"]
    for enc in candidates:
        enc = {"shift_jis": "cp932", "shift-jis": "cp932", "sjis": "cp932",
               "x-sjis": "cp932", "windows-31j": "cp932"}.get(enc, enc)
        try:
            return body.decode(enc)
        except (LookupError, UnicodeDecodeError):
            continue
    return body.decode("utf-8", errors="replace")


def pdf_to_text(data: bytes) -> str:
    """PDF の本文を文字として取り出す。読めなければ、その旨を返す。"""
    try:
        import io
        from pypdf import PdfReader
        reader = PdfReader(io.BytesIO(data))
        parts = []
        for page in reader.pages[:PDF_MAX_PAGES]:
            parts.append(page.extract_text() or "")
            if sum(len(p) for p in parts) > FETCH_MAX_CHARS:
                break
        text = "\n".join(parts).strip()
    except ImportError:
        return "PDFを読むには pypdf が必要です（pip install pypdf）。"
    except Exception as e:
        return f"PDFの本文を読めませんでした: {e}"
    return text or "PDFから文字を取り出せませんでした（画像だけのPDFの可能性があります）。"


def fetch_url(url: str) -> str:
    """
    URLを取得して本文テキストを返す。

    以前は生のHTMLを先頭3000文字返していたため、タグとJSでほとんどが埋まり、
    本文にたどり着かないことが多かった。タグを除去したうえで上限を広げている。
    """
    if not web_access_enabled():
        return WEB_DISABLED
    # urllib は file:// も開けるので、作業ディレクトリの外のファイルを読む抜け道になる
    url = (url or "").strip()
    if not url.lower().startswith(("http://", "https://")):
        return "エラー: 取得できるのは http:// か https:// のURLだけです。"
    try:
        req = urllib.request.Request(
            url,
            headers={"User-Agent": "Mozilla/5.0"}
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            body = resp.read(FETCH_MAX_BYTES)
            ctype = resp.headers.get("Content-Type", "") or ""
    except Exception as e:
        return f"エラー: {e}"

    # 官公庁の統計は PDF にしか無いことが多い。以前はバイト列をそのまま
    # 文字列にしていたため、「%PDF-1.5」や圧縮データのかけらが数値として
    # 台帳に入り、本文の数字は1つも読めていなかった（実測、出生数）
    if body[:5] == b"%PDF-" or "application/pdf" in ctype:
        text = pdf_to_text(body)
    else:
        raw = decode_body(body, ctype)
        if looks_binary(raw):
            return "本文を読めませんでした（テキストではないファイルです）。"
        text = html_to_text(raw) if "<" in raw[:1000] else raw
    if not text.strip():
        return "本文を抽出できませんでした（JavaScriptで描画されるページの可能性があります）。"
    if len(text) > FETCH_MAX_CHARS:
        # 途中で切れたことを明示する。印が無いと、切れた先にあった数値を
        # 書いたのか、無いところから作ったのかを後段が区別できない
        from numeric import TRUNCATION_MARK
        return text[:FETCH_MAX_CHARS] + TRUNCATION_MARK
    return text


# ===== Web検索: プロバイダごとの実装 =====

def _url_line(href: str) -> str:
    """
    検索結果の URL 行。開ける URL（http/https）でなければ行ごと出さない。

    DuckDuckGo の結果に、検索サイト内の転送用の相対パス（/go/v1/…）が
    入ることがある（実測）。元の URL には戻せず、そのまま載せると
    取得にも失敗し、出典の一覧に開けない URL が並ぶ。
    """
    href = (href or "").strip()
    if href.startswith(("http://", "https://")):
        return f"URL: {href}\n"
    return ""


def _search_duckduckgo(query: str) -> str:
    """DuckDuckGoで検索（APIキー不要、デフォルト）"""
    try:
        from ddgs import DDGS
        results = []
        with DDGS() as ddgs:
            for r in ddgs.text(query, max_results=3):
                snippet = r.get('body', '')[:200]
                results.append(
                    f"タイトル: {r.get('title', '')}\n"
                    + _url_line(r.get('href', ''))
                    + f"概要: {snippet}"
                )
        if results:
            return "\n---\n".join(results)
        return "検索結果が見つかりませんでした。"
    except Exception as e:
        return f"検索エラー: {e}"


def _search_tavily(query: str, api_key: str) -> str:
    """Tavily APIで検索（AIエージェント向け、無料枠あり）"""
    try:
        body = json.dumps({
            "api_key": api_key,
            "query": query,
            "max_results": 3,
        }).encode("utf-8")
        req = urllib.request.Request(
            "https://api.tavily.com/search",
            data=body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        results = []
        for r in data.get("results", [])[:3]:
            snippet = (r.get("content", "") or "")[:250]
            results.append(
                f"タイトル: {r.get('title', '')}\n"
                f"URL: {r.get('url', '')}\n"
                f"概要: {snippet}"
            )
        if results:
            return "\n---\n".join(results)
        return "検索結果が見つかりませんでした。"
    except Exception as e:
        return f"検索エラー（Tavily）: {e}"


def _search_google(query: str, api_key: str, cse_id: str) -> str:
    """Google Custom Search JSON APIで検索"""
    try:
        params = urllib.parse.urlencode({
            "key": api_key,
            "cx": cse_id,
            "q": query,
            "num": 3,
        })
        url = f"https://www.googleapis.com/customsearch/v1?{params}"
        with urllib.request.urlopen(url, timeout=15) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        results = []
        for r in data.get("items", [])[:3]:
            snippet = (r.get("snippet", "") or "")[:250]
            results.append(
                f"タイトル: {r.get('title', '')}\n"
                f"URL: {r.get('link', '')}\n"
                f"概要: {snippet}"
            )
        if results:
            return "\n---\n".join(results)
        return "検索結果が見つかりませんでした。"
    except Exception as e:
        return f"検索エラー（Google）: {e}"


def _search_brave(query: str, api_key: str) -> str:
    """Brave Search APIで検索"""
    try:
        params = urllib.parse.urlencode({"q": query, "count": 3})
        url = f"https://api.search.brave.com/res/v1/web/search?{params}"
        req = urllib.request.Request(
            url,
            headers={"Accept": "application/json", "X-Subscription-Token": api_key},
        )
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        results = []
        for r in data.get("web", {}).get("results", [])[:3]:
            snippet = (r.get("description", "") or "")[:250]
            results.append(
                f"タイトル: {r.get('title', '')}\n"
                f"URL: {r.get('url', '')}\n"
                f"概要: {snippet}"
            )
        if results:
            return "\n---\n".join(results)
        return "検索結果が見つかりませんでした。"
    except Exception as e:
        return f"検索エラー（Brave）: {e}"


def _search_searxng(query: str, base_url: str) -> str:
    """
    SearXNG（自前で立てる検索サーバー）で検索する。APIキーは不要。

    JSON 形式の応答を使うため、SearXNG 側の settings.yml で
    search.formats に json を入れておく必要がある（既定は html のみ）。
    入っていないと 403 が返るので、その旨をエラーに書く。
    """
    try:
        params = urllib.parse.urlencode({"q": query, "format": "json"})
        url = base_url.rstrip("/") + "/search?" + params
        req = urllib.request.Request(url, headers={"Accept": "application/json"})
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        results = []
        for r in data.get("results", [])[:3]:
            snippet = (r.get("content", "") or "")[:250]
            results.append(
                f"タイトル: {r.get('title', '')}\n"
                f"URL: {r.get('url', '')}\n"
                f"概要: {snippet}"
            )
        if results:
            return "\n---\n".join(results)
        return "検索結果が見つかりませんでした。"
    except urllib.error.HTTPError as e:
        if e.code == 403:
            return ("検索エラー（SearXNG）: 403。SearXNG の settings.yml で "
                    "search.formats に json を追加してください。")
        return f"検索エラー（SearXNG）: {e}"
    except Exception as e:
        return f"検索エラー（SearXNG）: {e}"


def web_search(query: str) -> str:
    """
    Web検索を実行する。
    使用するプロバイダはagent-studioの「⚙️ 設定」タブで切り替え可能。
    デフォルトはAPIキー不要のDuckDuckGo。「使わない」にすると外へ問い合わせない。
    """
    if not web_access_enabled():
        return WEB_DISABLED
    settings = _read_settings()
    provider = settings.get("search_provider", "duckduckgo")

    if provider == "tavily":
        api_key = settings.get("tavily_api_key", "").strip()
        if api_key:
            return _search_tavily(query, api_key)
        # キー未設定ならDuckDuckGoにフォールバック

    elif provider == "google":
        api_key = settings.get("google_api_key", "").strip()
        cse_id = settings.get("google_cse_id", "").strip()
        if api_key and cse_id:
            return _search_google(query, api_key, cse_id)

    elif provider == "brave":
        api_key = settings.get("brave_api_key", "").strip()
        if api_key:
            return _search_brave(query, api_key)

    elif provider == "searxng":
        base_url = settings.get("searxng_url", "").strip()
        if base_url:
            return _search_searxng(query, base_url)

    return _search_duckduckgo(query)


def suggest_keywords(query: str) -> str:
    """指定キーワードに対するサジェスト（Google Suggest API）を取得する"""
    if not web_access_enabled():
        return WEB_DISABLED
    try:
        url = f"https://www.google.com/complete/search?client=firefox&hl=ja&q={urllib.parse.quote(query)}"
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read().decode("utf-8"))

        if isinstance(data, list) and len(data) >= 2 and isinstance(data[1], list):
            suggestions = data[1][:10]
            if suggestions:
                return f"「{query}」に関連してよく検索されるキーワード:\n" + "\n".join(
                    f"- {s}" for s in suggestions
                )
        return f"「{query}」のサジェストが取得できませんでした。"
    except Exception as e:
        return f"サジェスト取得エラー: {e}"


def list_saved_tools(arg: str = "") -> str:
    """agent-studioに保存されている検証済みツール（Type1）の一覧を取得する"""
    try:
        if not os.path.exists(AGENT_STUDIO_DB):
            return "保存済みツールDBが見つかりません。agent-studioが初期化されていない可能性があります。"
        conn = sqlite3.connect(AGENT_STUDIO_DB)
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            "SELECT id, name, description FROM tools WHERE status = 'verified' ORDER BY name"
        ).fetchall()
        conn.close()

        if not rows:
            return "検証済みのツールはありません。"

        lines = ["利用可能な検証済みツール:"]
        for r in rows:
            desc = r["description"] or "（説明なし）"
            lines.append(f"- ID: {r['id']} / 名前: {r['name']} / 説明: {desc}")
        return "\n".join(lines)
    except Exception as e:
        return f"エラー: {e}"


def run_saved_tool(tool_id: str) -> str:
    """agent-studioに保存されている検証済みツール（Type1）を実行して結果を返す"""
    try:
        if not os.path.exists(AGENT_STUDIO_DB):
            return "エラー: agent-studioのDBが見つかりません"

        conn = sqlite3.connect(AGENT_STUDIO_DB)
        conn.row_factory = sqlite3.Row
        row = conn.execute(
            "SELECT id, name, code, status FROM tools WHERE id = ?", (tool_id.strip(),)
        ).fetchone()
        conn.close()

        if not row:
            return f"エラー: ツール ID '{tool_id}' が見つかりません。list_saved_toolsで一覧を確認してください。"
        if row["status"] != "verified":
            return f"エラー: ツール '{row['name']}' (ID: {tool_id}) は未検証です。検証済みのツールのみ実行できます。"

        # 検証済みツールは executor.run_tool と同じプロファイルで実行する
        # （呼び出し元がUIかエージェントかで実行環境が変わらないようにする）
        from sandbox import (
            execute_in_sandbox, build_sandbox_env, PROFILE_VERIFIED_TOOL,
        )

        result = execute_in_sandbox(
            row["code"],
            env=build_sandbox_env(),
            **PROFILE_VERIFIED_TOOL,
        )

        output_parts = [f"[ツール '{row['name']}' 実行結果]"]
        if result["success"]:
            output_parts.append("ステータス: 成功")
            output_parts.append(f"出力:\n{result['stdout']}" if result["stdout"] else "（出力なし）")
        else:
            output_parts.append("ステータス: エラー")
            if result["stderr"]:
                output_parts.append(f"stderr:\n{result['stderr']}")
            if result["stdout"]:
                output_parts.append(f"stdout:\n{result['stdout']}")
        return "\n".join(output_parts)

    except Exception as e:
        return f"エラー: {e}"


# ツールレジストリ
TOOL_REGISTRY = {
    # verifiable: True のツールだけが、graph.py の verify_tool ノードで
    # 「結果がクエリの意図に答えているか」をLLMに判定させる対象になる。
    # run_shell/fetch_url/run_saved_tool等は「関連性」という概念自体が
    # 存在しない（成功/失敗はあっても的外れという状態がない）ため対象外。
    "read_file": {"fn": read_file, "permission": "read", "verifiable": False},
    "write_file": {"fn": write_file, "permission": "write", "verifiable": False},
    "list_directory": {"fn": list_directory, "permission": "read", "verifiable": False},
    "run_shell": {"fn": run_shell, "permission": "execute", "verifiable": False},
    "fetch_url": {"fn": fetch_url, "permission": "read", "verifiable": False},
    "web_search": {"fn": web_search, "permission": "read", "verifiable": True},
    # サジェスト一覧は「クエリの意図に答えているか」という判定になじまない。
    # 実際に妥当なサジェストへ「不十分」と判定し、劣化したクエリを提案していた。
    "suggest_keywords": {"fn": suggest_keywords, "permission": "read", "verifiable": False},
    "list_saved_tools": {"fn": list_saved_tools, "permission": "read", "verifiable": False},
    "run_saved_tool": {"fn": run_saved_tool, "permission": "execute", "verifiable": False},
}


def is_tool_verifiable(name: str) -> bool:
    """指定したツールが verify_tool ノードでの品質チェック対象かどうか"""
    if name in WEB_TOOLS and not web_access_enabled():
        return False          # 検索していないので、判定する結果が無い
    tool = TOOL_REGISTRY.get(name)
    return bool(tool and tool.get("verifiable", False))


def get_tool_fn(name: str):
    """ツール名から関数を取得する"""
    tool = TOOL_REGISTRY.get(name)
    return tool["fn"] if tool else None


def get_tool_names() -> list[str]:
    """使えるツール名の一覧（Web を止めているときは、その分を除く）"""
    web = web_access_enabled()
    return [n for n in TOOL_REGISTRY if web or n not in WEB_TOOLS]


def build_workspace_context() -> str:
    """作業ディレクトリの状態を文字列で返す"""
    root = _host_path(HOST_WORKSPACE)
    if not os.path.exists(root):
        return "作業ディレクトリが存在しません。"
    try:
        entries = []
        for name in sorted(os.listdir(root)):
            full = os.path.join(root, name)
            if os.path.isdir(full):
                entries.append(f"[DIR] {name}/")
            else:
                size = os.lstat(full).st_size
                entries.append(f"[FILE] {name} ({size} bytes)")
        if entries:
            return f"作業ディレクトリ: {WORKSPACE}\n" + "\n".join(entries)
        return f"作業ディレクトリ {WORKSPACE} は空です。"
    except Exception as e:
        return f"作業ディレクトリの取得に失敗: {e}"