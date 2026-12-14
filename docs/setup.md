# セットアップの詳細

README の「はじめかた」より詳しい設定の説明。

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
