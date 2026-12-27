"""python -m api で本番相当の起動（web/dist を配る1プロセス）。

待ち受けアドレスの既定は 127.0.0.1（このマシンからだけ開ける）。
API には認証が無いため、外から開ける状態を既定にしない。

VM（VirtualBox の NAT とポート転送など）や別マシンのブラウザから開く場合は、
HOST=0.0.0.0 を明示して起動する。その場合、到達できる範囲は
ポート転送やファイアウォールの側で絞ること（docs/tech-debt.md S1）。
"""

import os

import uvicorn

if __name__ == "__main__":
    uvicorn.run("api.main:app", host=os.environ.get("HOST", "127.0.0.1"),
                port=int(os.environ.get("PORT", "8000")), reload=False)
