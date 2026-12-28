// src/pages/NewTask.tsx — 「新規タスク」の最初の画面。ツールかエージェントかを選ぶ。

import { Link } from 'react-router-dom'

const KINDS = [
  {
    to: '/tasks/new/tool',
    icon: '🔧',
    title: 'ツール',
    body: 'やりたいことを書くと、AI が Python のコードにします。実行するときは LLM を使わず、毎回同じ処理をします。',
    example: '例: CSV の集計、ファイルの変換、決まったデータの取得',
  },
  {
    to: '/tasks/new/agent',
    icon: '🧠',
    title: 'エージェント',
    body: '指示を渡すと、実行のたびに AI が手順を考えて進めます。保存したツールを使わせることもできます。',
    example: '例: 調べもの、要約、手順が決まっていない作業',
  },
]

export function NewTaskPage() {
  return (
    <>
      <header className="page-header">
        <div>
          <div className="kicker">New Task</div>
          <h2 className="page-title">新しいタスク</h2>
        </div>
      </header>
      <div className="page-body">
        <p style={{ margin: '0 0 16px' }}>どちらを作りますか？</p>
        <div className="card-choices">
          {KINDS.map((k) => (
            <Link key={k.to} to={k.to} className="card-flat card-choice">
              <div className="card-choice-title">{k.icon} {k.title}</div>
              <p>{k.body}</p>
              <div className="cell-sub">{k.example}</div>
            </Link>
          ))}
        </div>
      </div>
    </>
  )
}
