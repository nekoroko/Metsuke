# Metsuke

**使ってよいと許可されたLLMだけで、ちゃんと仕事をさせるためのエージェント基盤。**

- APIキーはあるのに、使えるアプリが無い
- ローカルLLMを動かす環境はあるのに、チャット以外に使えていない
- AIにPythonを書かせて実行させたいが、自分のPCで直接は動かしたくない

Metsuke は、LM Studio などのローカルLLMや、OpenAI互換API・Anthropic APIにつないで動く
Web アプリです。AIにツール（Pythonコード）を作らせ、隔離したコンテナの中で実行し、
決まった時刻に自動で回せます。データは自分の環境から外に出ません。

<!-- TODO: 画面のスクリーンショット / GIF（#14） -->

## できること

- **ツールを作らせる**: やりたいことを日本語で書くと、AIがPythonコードを書き、
  コンテナ内で試し実行し、エラーなら自分で直します。人がレビューして保存したものだけが本番で動きます
- **調べものを任せる**: エージェントがWeb検索・ページ取得・コード実行を組み合わせて調べ、
  出典付きでまとめます
- **定期実行**: ツールもエージェントもcron式でスケジュール実行できます
- **数字のごまかしを止める**: 回答に出てきた数値を、取ってきた出典と**機械的に**突き合わせ、
  出典に無い数字や桁の取り違えを差し戻します（下の「名前について」）

## 名前について

**Metsuke（めつけ）** は「目付」— 見張る役、見て確かめる役から取っています。
エージェントが出した答えをそのまま返さず、別のレビュアーが数値と出典を
機械的に照合してから返す、というこのアプリの作りに由来します。


LLMに「自分の回答を見直して」と頼むだけでは止まらない間違いがあります。
実例では、検索結果の「売上高約83兆ウォン（約9兆円）」をAIが「約9兆ウォン（約9兆円）」と
書き換え、別のLLMにファクトチェックさせても見逃されました。Metsuke はこの照合を
LLMに任せず、数値と単位を機械的に照合しています（経緯は
[docs/accuracy-improvements.md](docs/accuracy-improvements.md)）。

## 必要なもの

- **Linux 環境**（Ubuntu 24.04 で確認。Windows は WSL2 または VM の中で）
- **Python 3.12 以上**、**Node.js 18 以上**（画面のビルド用）
- **Podman**（AIが書いたコードはすべてコンテナの中で実行します）
- **LLM**: 次のどれか
  - ローカルLLM（LM Studio / Ollama / vLLM など、OpenAI互換APIを持つもの）
  - OpenAI互換API（OpenAI、Bedrock の Access Gateway、Gemini、LiteLLM など）
  - Anthropic API

ローカルLLMの目安: VRAM 8GB以上、Context Length 8192 以上、8B〜12B程度の指示調整済みモデル。

## 構成の選び方

AIが書いたコードを、何で隔離して動かすかで5通りあります。

| 構成 | 隔離 | 導入の手間 | 状態 |
|---|---|---|---|
| **Windows + VM（VirtualBox）+ Podman** | VM と Podman の二重 | 中 | **動作確認済み** |
| Windows + Podman Desktop | Podman（中で WSL2 を使う） | 中 | 未確認 |
| VM のみ（Podman 無し） | VM | 小 | 未確認。`METSUKE_SANDBOX=none` で起動 |
| Linux + Podman | Podman | 小 | 未確認 |
| macOS + Podman Desktop | Podman（中で VM を使う） | 中 | 一部確認。Intel Mac で、ツールの生成と実行を確認（スケジュール実行などは未確認）。Intel Mac には注意点あり（下記） |

LLM はどの構成でも、同じマシンでも別のマシン（推論サーバー）でも構いません。
**Intel Mac の場合**: LM Studio は Intel Mac に対応していません（Apple Silicon のみ）。
LLM は別のマシンの推論サーバー（Windows の LM Studio など）に LAN 経由でつなぐか、
クラウドの API を使ってください。また、Podman 6 は Intel Mac に対応しておらず、
Podman Desktop が Intel Mac 向けに Podman 5 を同梱するのは 2027年6月第2週ごろまでの予定です。
Homebrew の `podman` は Intel Mac では入りません。詳しくは [docs/setup.md](docs/setup.md#macos-で動かす場合)。

「VM のみ」は、VM そのものを使い捨ての隔離環境として扱う構成です。
コンテナを使わない分、**通信の遮断やファイルの隔離が無くなる**ので、ホストのPCでは
使わないでください（詳しくは [docs/setup.md](docs/setup.md#vm-のみで動かすpodman-無し)）。

## はじめかた

Ubuntu（WSL2 / VM を含む）の場合:

```bash
sudo apt install -y podman python3-venv nodejs npm
git clone https://github.com/nekoroko/Metsuke.git
cd Metsuke
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cd web && npm ci && npm run build && cd ..
python -m api
```

ブラウザで `http://localhost:8000` を開き、「設定」でLLMの接続先を入れます
（LM Studio を同じマシンで動かしているなら `http://localhost:1234/v1`）。

- 初めてコードを実行するとき、コンテナのイメージを自動でビルドします（数分、ネットワークが必要）
- VM の中で動かしてホストのブラウザから開く場合は [docs/setup.md](docs/setup.md#vmvirtualboxの中で動かす場合) を参照してください
- 検索はAPIキー無しの DuckDuckGo で動きます。Tavily / Brave のキーを入れるか、
  自前の [SearXNG](https://docs.searxng.org/) を指定すると精度が上がります

## 画面構成

| 画面 | できること |
|---|---|
| タスク | エージェントに任せる仕事を登録して実行する |
| 実行履歴 | 実行の進み具合・結果・所要時間を見る |
| ライブラリ | AIにツールを作らせ、試し実行して保存する |
| スケジュール | タスクやツールを定期実行する |
| 設定 | LLMの接続先、検索プロバイダ、ツールが使えるライブラリなど |
| ヘルプ | 画面内の使い方 |

## 使い方

### Type 1: ツール（固定処理、LLM不要で実行）

「ライブラリ → ＋ 新規ツール」でAIにツールを作らせます。ファイル集計、ログ解析など
毎回同じ処理をするタスクに向いています。

1. やりたいことを自然言語で入力 → AIがPythonコードを生成
2. Podmanサンドボックスでプレビュー実行して安全性を確認
3. エラーが出た場合は「AIに修正させる」ボタンで自動修正
4. コードレビュー・セキュリティレビューを自動実行
5. 「検証済み」として保存すると、手動実行・スケジュール実行の対象になる
   （実行環境はプレビュー時と同じサンドボックスなので、挙動は変わりません）

### Type 2: エージェント（動的判断、LLMが自律実行）

「タスク → 新規タスク」で、調査・要約・判断が必要なタスクを登録します。
毎回LLMが状況を見て判断するため、Type 1では対応できないタスク
（最新ニュースの調査、異常検知後の深掘り等）に向いています。

エージェントタスクには、使用可能なType1ツールを紐付けられます。
「ログを収集するツール」＋「収集結果を分析するエージェント」のような
組み合わせワークフローが組めます。

### スケジュール実行

Type1/Type2どちらのタスクも、cron式で定期実行を登録できます。
実行はバックグラウンドジョブとして投入されるため、ブラウザを閉じても
処理は継続します。「実行履歴」画面で進捗・結果を確認できます。


## 安全のための作り

- AIが書いたコード・コマンドは、すべて使い捨てのコンテナで実行します
  （ルートは読み取り専用、メモリ512MB、CPU 1コア、実行後に何も残らない）
- エージェントが実行時に組んだコードは、ネットワークを遮断して動かします
- AIは自分で使えるライブラリを増やせません。増やすのは人が設定画面で行います
- 画面のサーバーは、既定ではこのマシンからだけ開けます
- LLMのAPIキーはコンテナに渡しません

詳しくは [docs/architecture.md](docs/architecture.md#サンドボックス実行)。

## ドキュメント

- [docs/setup.md](docs/setup.md): LLM・検索・サンドボックスの設定、VMで動かす場合、開発時の起動
- [docs/architecture.md](docs/architecture.md): エージェントの流れ、サンドボックス、権限の考え方
- [docs/accuracy-improvements.md](docs/accuracy-improvements.md): 数値照合の仕組みと、実データで直してきた記録
- [docs/web-ui.md](docs/web-ui.md): Web UI の実装メモ

旧UI（Streamlit 版）も `streamlit run app_streamlit.py` で起動できます（同じDBを使います）。

## 既知の制約

- **APIに認証がありません。** 1人で自分のPC（またはVM）から使う前提です。
  複数人で使う構成は未対応です（[#4](https://github.com/nekoroko/Metsuke/issues/4) / [#5](https://github.com/nekoroko/Metsuke/issues/5)）。
- Windowsネイティブでの動作は未検証です（WSL2上での利用を推奨）。
- 外部への通信は「検証済みツールはすべて許可 / エージェントが組んだコードはすべて遮断」の
  二択です。ドメイン単位の許可リストは対応予定です（[#16](https://github.com/nekoroko/Metsuke/issues/16)）。
- 検索の精度はDuckDuckGo利用時は限定的です。重要な調査タスクでは
  Tavily等のAPIキー設定を推奨します。
- ローカルLLMの推論品質は、モデルサイズ・量子化レベルに強く依存します。
  複雑な判断・重要度の取捨選択が必要なタスクは、大きいモデルやAPI
  （Claude/GPT等）の方が精度が高くなる傾向があります。

## ライセンス

[Apache License 2.0](LICENSE)（Copyright 2026 nekoroko）。

このライセンスは、LICENSE ファイルを追加する前のものを含め、**このリポジトリの
全履歴に適用されます**（著作者は nekoroko 単独のため、過去の版についても
許諾できます）。

商用利用・改変・再配布ができます。フォークして自分の用途に合わせて書き換えても、
その成果を公開する義務はありません。条件は、`LICENSE` と `NOTICE` を配布物に
含めることと、変更したファイルにその旨を記載することです。

**無保証です。** このアプリはLLMが生成したコードを実際に実行します。実行は
Podmanコンテナ内に隔離し、エージェントが書いたコードは既定でネットワークを
遮断して動かしますが（`sandbox.py`）、隔離が破られないことを保証するものでは
ありません。自分の管理下にあるマシンで、失って困るデータのない環境で
使ってください。
