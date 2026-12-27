# セットアップの詳細

README の「入れ方」より詳しい設定の説明。

## 環境ごとの構成

AIが書いたコードを、何で隔離して動かすかで5通りあります。

| 構成 | 隔離 | 導入の手間 | 状態 |
|---|---|---|---|
| **Windows + VM（VirtualBox）+ Podman** | VM と Podman の二重 | 中 | **動作確認済み** |
| Windows + Podman Desktop | Podman（中で WSL2 を使う） | 中 | 未確認（[分かっていること](#windows-に直接入れる場合vm-無し)） |
| VM のみ（Podman 無し） | VM | 小 | 未確認。`METSUKE_SANDBOX=none` で起動 |
| Linux + Podman | Podman | 小 | 未確認 |
| macOS + Podman Desktop | Podman（中で VM を使う） | 中 | 一部確認。Intel Mac で、ツールの生成と実行、エージェントの実行を確認（スケジュール実行は未確認）。Intel Mac には注意点あり（下記） |

LLM はどの構成でも、同じマシンでも別のマシン（推論サーバー）でも構いません。
**Intel Mac の場合**: LM Studio は Intel Mac に対応していません（Apple Silicon のみ）。
LLM は別のマシンの推論サーバー（Windows の LM Studio など）に LAN 経由でつなぐか、
クラウドの API を使ってください。また、Podman 6 は Intel Mac に対応しておらず、
Podman Desktop が Intel Mac 向けに Podman 5 を同梱するのは 2027年6月第2週ごろまでの予定です。
Homebrew の `podman` は Intel Mac では入りません。詳しくは [docs/setup.md](#macos-で動かす場合)。

「VM のみ」は、VM そのものを使い捨ての隔離環境として扱う構成です。
コンテナを使わない分、**通信の遮断やファイルの隔離が無くなる**ので、ホストのPCでは
使わないでください（詳しくは [docs/setup.md](#vm-のみで動かすpodman-無し)）。

## LLM接続設定


起動後、「設定」画面から接続先を設定してください。

- **ローカルLLM（デフォルト）**: Base URL・モデル名を指定
- **API**: プロバイダ種別を選んで接続
  - **OpenAI互換エンドポイント**: OpenAI本家、AWS Bedrock（Access Gateway経由）、Google Gemini、LiteLLM Proxy等
  - **Anthropic（ネイティブ）**: `langchain-anthropic` 経由でClaude APIに直接接続。
    OpenAI互換レイヤーはAnthropic公式が「本番用途には非推奨」としているため、
    Extended Thinking等の機能をフルに使うにはこちらを推奨

設定は `agent_studio.db` に保存され、Web UI・Streamlit 版・`run.py` /
`verify_run.py` のすべてが同じDBを参照します。一度設定すれば全部に反映されます。

DBの場所は `paths.py` で一元管理しており、既定は `~/.local/share/agent-studio/`
です（実行時のカレントディレクトリに依存しません）。別の場所を使う場合は
環境変数 `AGENT_STUDIO_DB` でパスを指定してください。

### ローカルLLMサーバーの選択肢

LM Studioでの動作を主に検証していますが、OpenAI互換APIを持つ推論サーバーであれば
理論上は他のものでも動作するはずです（LM Studio以外は未検証）。

| サーバー | 特徴 |
|---|---|
| **LM Studio** | GUI操作でモデル管理・ロード設定ができる。本プロジェクトの検証環境 |
| **Ollama** | セットアップが最も簡単（`ollama serve`のみ）。単一ユーザー向け |
| **vLLM** | 高スループット。複数ユーザーでの同時利用を想定するならこちら |
| **llama.cpp（サーバー単体）** | 依存が少なく軽量。エッジ環境向け |

切り替える場合は「設定 → LLM」のBase URLを対象サーバーのエンドポイント
（例: Ollamaなら `http://localhost:11434/v1`）に変更するだけです。

### 最大出力トークン数（max_tokens）について

接続先がローカルかAPIかに関わらず、実際の上限は環境ごとに異なります
（ローカルはサーバー側のContext Length設定次第、APIはモデル・プロバイダ次第）。
「APIだから大きい値で決め打ち」「ローカルだから小さい値で決め打ち」という
実装は、環境によって不正確になりズレます。

そのため本アプリでは、Local / OpenAI互換API / Anthropic のいずれの設定画面にも
「最大出力トークン数」の入力欄と「🔌 接続テスト（自動取得を試す）」ボタンを
共通で用意しています。

- **接続テストの成功率はプロバイダ次第**です。Anthropicは公式Models APIで
  確実に取得できます。それ以外（ローカルサーバー、OpenAI互換API全般）は
  実装によって対応状況がまちまちで、多くの場合は失敗します
  （標準のOpenAI API仕様には含まれない情報のため）。
- **自動取得に失敗した場合は手入力してください。** ローカルならサーバー側の
  設定画面（例: LM Studioの「Load」タブのContext Length）を確認、
  APIなら各プロバイダのドキュメントを確認してください。
- 値は「設定」画面で保存した内容がそのまま使われます。
  未設定の場合のみ、コード内の保守的な既定値（ローカル: 1500 / API: 4000）に
  フォールバックします。


## 検索プロバイダ設定（任意）


デフォルトはAPIキー不要のDuckDuckGoです。精度を上げたい場合は
「設定」画面からTavily / Google Custom Search / Brave Searchの
APIキーを設定できます（未設定時は自動的にDuckDuckGoにフォールバックします）。

なお、Google Custom Search JSON APIは2026年時点で新規顧客の受付を終了しています。
既存のプログラム可能検索エンジンをお持ちの方以外は、Tavily または Brave Search を
推奨します。

「使わない」を選ぶと、エージェントの Web 検索・キーワード候補の取得・ページ取得が止まります。
「リサーチ（ステートマシン）」は検索が前提なので、選んでいても「ReActループ（汎用）」で動きます。
止まらないのは、保存済みツールの通信、クラウドの LLM を設定した場合の LLM とのやり取り、
`METSUKE_SANDBOX=none` で動かしているときのエージェントのコードの通信です。


## サンドボックスイメージ


AI生成コードのプレビュー実行には専用のコンテナイメージを使いますが、
**手動でビルドする必要はありません**。初回のプレビュー実行時に自動でビルドされます
（数分かかります。このときだけネットワークが必要です）。

素の `python:3.12-slim` には標準ライブラリしか入っていないため、専用イメージが
無いと pandas / requests / ddgs 等を使うツールは `ModuleNotFoundError` になります
（サンドボックスは通信を遮断するので、コンテナ内での `pip install` もできません）。

事前にビルドしておきたい場合は、以下を実行しても構いません。

```bash
podman build -t agent-studio-sandbox:latest .
```

自前で用意したイメージを使う場合は、環境変数 `AGENT_SANDBOX_IMAGE` で指定します。
その場合は自動ビルドの対象外になり、イメージの管理は利用者側の責任になります。


## Context Length が 8192 未満の環境について


4096トークンでも動作しますが、Thinking/Reasoning機能を持つモデルや、
複数ステップにまたがる複雑なタスクでは、トークン予算が不足して
応答が途中で打ち切られやすくなります。

これに対して以下の耐性機構を実装済みです。動かなくなることは避けられますが、
快適に使うには8192以上のContext Lengthを推奨します。

- **自動継続**: 応答がトークン上限で切れた場合、続きを自動的に追加取得して結合する。
  本文（content）が空のままトークン上限に達した場合（Thinkingだけで予算を
  使い切ったケース）は、直前の思考の続きから検討を再開させる形で対応する
- **ステップ予算に応じた収束制御**: 残りステップ数が少なくなると、新規調査を控えて
  今ある情報をまとめる方向に自動で誘導する
- **強制収束**: それでもステップ上限に達した場合、今までの情報だけで
  簡潔な回答を1回だけ強制的に生成し、エラー落ちを防ぐ
- **Thinking検知と予算調整**: Reasoning機能を無効化できないモデル/設定でも、
  実際にThinkingが行われたことを検知し、以降のトークン予算・継続回数を自動的に広げる


## VM（VirtualBox）の中で動かす場合

ホストのブラウザから開くには、全インターフェースで待ち受けて起動します。

```bash
HOST=0.0.0.0 python -m api
```

VMのネットワーク設定でポート転送（ゲスト 8000 → ホスト 8000）を追加し、
**ホストIPを `127.0.0.1`** にしてください。空欄や `0.0.0.0` にすると、
同じLAN上の他の端末からも設定を書き換えられます。

VirtualBox の NAT からホストの LM Studio に繋ぐ場合、LLMの Base URL は
`http://10.0.2.2:1234/v1` です（NATから見たホスト）。LM Studio 側で
「Serve on Local Network」をONにする必要がある場合があります。

## VM のみで動かす（Podman 無し）

VM そのものを隔離環境として使い、Podman を入れずに動かす構成です。

```bash
pip install -r requirements-tools.txt      # ツールが使うライブラリを venv に入れる
METSUKE_SANDBOX=none HOST=0.0.0.0 python -m api
```

コンテナの代わりに Metsuke 自身の Python で直接実行します。**次の制限が無くなります。**

| | Podman あり | `METSUKE_SANDBOX=none` |
|---|---|---|
| エージェントが組んだコードの通信遮断 | あり | **なし** |
| 見えるファイルの範囲 | 作業ディレクトリと指定したマウントだけ | **このユーザーが読めるもの全部**（設定DBを含む） |
| メモリ・プロセス数の上限 | あり | なし |
| タイムアウト | あり | あり |
| ホストの環境変数 | 渡さない | 渡さない（検索キーなど必要なものだけ渡す） |

- 切り替えは環境変数だけです。API に認証が無いため、画面から隔離を外せる作りにはしていません
- 有効になっていると、画面のサイドバーに「隔離なし（VMのみ）」と出て、起動時のログにも警告が出ます
- 「サンドボックスのファイルアクセス」の追加マウントは使われません（そのままのパスで読めるため）
- VM のスナップショットを取っておき、壊れたら戻せるようにしておくことを勧めます

## macOS で動かす場合

Intel Mac と Anthropic API の組み合わせで、ツールの生成と実行、エージェントの実行（Web 検索を止めた場合を含む）を確認しています。スケジュール実行は未確認です。

### Podman

[Podman Desktop](https://podman-desktop.io/downloads/macos) のインストーラーを使います。

- **Intel Mac**: Homebrew の `podman` は Apple Silicon 専用になっていて入りません。
  Podman 6 は Intel Mac に対応しておらず、Podman Desktop の Intel 版・Universal 版の
  インストーラーには Podman 5 が同梱されます。この同梱は、上流の Podman 5.8 系の
  サポートが終わる **2027年6月第2週ごろまで**の予定で、その間もセキュリティ修正と
  重大なバグ修正だけです（[Podman Desktop のお知らせ](https://podman-desktop.io/blog/intel-mac-podman-6-transition)）。
  Intel Mac は「お試し用」と考えるのが無難です
- **Apple Silicon**: Podman 6 が入ります

動作確認:

```bash
podman run --rm docker.io/library/python:3.12-slim python -c "print('podman ok')"
```

### 作業ディレクトリ

macOS の `/tmp` は `/private/tmp` へのリンクで、Podman が動く VM（podman machine）に
共有されるのは `/private` 側だけです。リンクのまま渡すと
`statfs /tmp/agent_workspace: no such file or directory` になります（Intel Mac で確認）。
Metsuke はマウントするときにリンクを解いた実パスを渡すので、通常は何もしなくて構いません。

それでもうまくいかない場合や、作業ディレクトリを別の場所に置きたい場合は、VM と共有されている
ホームディレクトリの下を指定してください。コンテナの中から見えるパスは変わりません。

```bash
mkdir -p ~/metsuke-workspace
METSUKE_WORKSPACE=~/metsuke-workspace python -m api
```

### Python（macOS）

macOS 付属や Anaconda の `python3` が古い（3.12 未満）場合は、[uv](https://docs.astral.sh/uv/) で
3.12 を入れて venv を作るのが手軽です。

```bash
uv venv --seed --python 3.12 .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### LLM

[LM Studio は Intel Mac に対応していません](https://lmstudio.ai/docs/app/system-requirements)
（Apple Silicon のみ）。Intel Mac では、別のマシンの推論サーバー（Windows の LM Studio など）に
LAN 経由でつなぐか、クラウドの API を使ってください。LAN 経由の場合、推論サーバー側で
「Serve on Local Network」などの設定が要ります。

## Windows に直接入れる場合（VM 無し）

**この構成は、まだ実機で動かしていません。** 以下は、コードと Podman のドキュメントから分かる範囲です。

Metsuke と Python は Windows の上で動き、AIが書いたコードだけが Podman（中は WSL2）のコンテナで動きます。

- 作業フォルダの既定 `/tmp/agent_workspace` は、Windows では**起動したドライブの直下**になります。
  C ドライブから起動したなら `C:\tmp\agent_workspace` です。フォルダは最初の実行時に自動で作られます
- コンテナの中から見えるパスは、どの OS でも `/tmp/agent_workspace` です。ツールのコードは変わりません
- `podman run -v` には `C:\tmp\agent_workspace:/tmp/agent_workspace` の形で渡します。
  Windows のパスをそのまま渡せることは [Podman の Windows 向け説明](https://github.com/containers/podman/blob/main/docs/tutorials/podman-for-windows.md)にあります

場所を決めておきたい場合は、起動する前に PowerShell で指定します。

```powershell
$env:METSUKE_WORKSPACE = "$HOME\metsuke-workspace"
python -m api
```

動いた、動かなかったという報告は [Issue](https://github.com/nekoroko/Metsuke/issues) にもらえると助かります。

## 作業フォルダの場所を変える

既定の作業フォルダは `/tmp/agent_workspace` です（Windows に直接入れた場合は[上の節](#windows-に直接入れる場合vm-無し)）。環境変数で別の場所にできます。
コンテナの中から見えるパスは `/tmp/agent_workspace` のままなので、ツールのコードは変えなくて構いません。

```bash
mkdir -p ~/metsuke-workspace
METSUKE_WORKSPACE=~/metsuke-workspace python -m api
```

この場合、処理したいファイルは `~/metsuke-workspace` に置きます。
`METSUKE_SANDBOX=none` のときはコンテナが無く、コードの中のパスは読み替えられないので、既定の場所のまま使ってください。

## SearXNG（自前の検索サーバー）を使う

[SearXNG](https://docs.searxng.org/) は自分で立てられる検索サーバーで、
複数の検索エンジンにまとめて問い合わせて結果を返します。APIキーは要りません。

```bash
podman run -d --name searxng -p 8888:8080 docker.io/searxng/searxng
```

Metsuke は JSON 形式で結果を受け取るので、SearXNG の `settings.yml` で
`search.formats` に `json` を追加してください（既定は `html` のみで、そのままだと 403 になります）。

```yaml
search:
  formats:
    - html
    - json
```

設定 → 検索 で「SearXNG」を選び、URL（例: `http://localhost:8888`）を入れます。
社内に1台置けば、外部へ出る検索の通信をそのサーバー1台にまとめられます。

## 開発時の起動

フロントを触りながら開発する場合は2プロセスに分けます。

```bash
uvicorn api.main:app --reload --port 8000   # API
cd web && npm run dev                        # http://localhost:5173（/api は 8000 へプロキシ）
```

テスト（LLM・Podman不要。モックで全経路を確認）:

```bash
pip install pytest httpx
python -m pytest -q tests
```

## 旧UI（Streamlit 版）

`streamlit run app_streamlit.py` で起動できます。Web UI と同じDBを使います。

## 名前の変更と内部識別子

リポジトリは `nekoroko/Metsuke` に改名済みです。一方、**以下の内部識別子は
旧名（`agent-studio` / `agent_studio`）のまま**にしてあります。

| 種類 | 値 |
|---|---|
| 設定DBのファイル名 | `agent_studio.db` |
| DBパスの環境変数 | `AGENT_STUDIO_DB` |
| DBの既定の置き場所 | `~/.local/share/agent-studio/` |
| サンドボックスのイメージ名 | `agent-studio-sandbox:latest` |
| Pythonのモジュール名 | `db.py` / `config.py` など（変更なし） |

これらを変えると、すでに動いている環境で保存済みの設定・タスク・実行履歴が
見つからなくなります。**表示名とリポジトリ名だけを Metsuke に変え、
データの互換性は保っています。**

### 改名前にクローンした場合

リポジトリ名を変えると旧URLはリダイレクトされますが、リモートは明示的に
書き換えておくのが安全です。

```bash
git remote set-url origin https://github.com/nekoroko/Metsuke.git
```

ローカルのディレクトリ名（`~/agent-studio` など）は、そのままで動きます。
DBの場所はディレクトリ名に依存しません。
