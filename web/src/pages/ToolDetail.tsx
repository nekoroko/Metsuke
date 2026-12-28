// src/pages/ToolDetail.tsx — ツール（Type1）の作成・編集・プレビュー・AI生成/修正。
//
// タスク一覧の「新規タスク › ツール」と「編集」から開く。
// 生成と修正は SSE で流れてくるので、途中経過をそのまま出す。

import { useEffect, useRef, useState } from 'react'
import { Link, Navigate, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { Play, Sparkles, Trash2, Wrench } from 'lucide-react'

import { api, streamPost } from '../api/client'
import { keys, useAgentTasks, useInvalidate, useTools } from '../api/hooks'
import type { Tool } from '../api/types'
import { Empty, Kicker, StatusTag, Tag } from '../components/ui'

export function ToolDetailPage({ isNew = false }: { isNew?: boolean } = {}) {
  const { toolId } = useParams<{ toolId: string }>()
  const navigate = useNavigate()
  const tools = useTools()

  const tool = isNew ? undefined : (tools.data ?? []).find((t) => t.id === toolId)

  if (!isNew && tools.isLoading) return <div className="page-body">読み込み中…</div>
  if (!isNew && !tool) return <Empty message="このツールは見つかりませんでした。" />

  return (
    <>
      <header className="page-header">
        <div>
          <div className="kicker">Tool</div>
          <h2 className="page-title">{tool ? tool.name : '新しいツール'}</h2>
        </div>
      </header>

      <div className="page-body">
        {tool ? (
          <>
            <ToolEditor tool={tool} onDeleted={() => navigate('/tasks')} />
            <UsedBy toolId={tool.id} />
          </>
        ) : (
          <Creator onCreated={(id) => navigate(`/tasks/tools/${id}`, { replace: true })} />
        )}
      </div>
    </>
  )
}

/** 以前の「ライブラリ」のURLを、対応する画面へ送る。 */
export function LibraryRedirect() {
  const [params] = useSearchParams()
  const id = params.get('tool')
  if (id) return <Navigate to={`/tasks/tools/${id}`} replace />
  return <Navigate to={params.get('new') === '1' ? '/tasks/new/tool' : '/tasks'} replace />
}

/** このツールを使えるようにしてあるエージェント。消す前に影響が分かるように出す。 */
function UsedBy({ toolId }: { toolId: string }) {
  const tasks = useAgentTasks()
  const users = (tasks.data ?? []).filter((a) => a.allowed_tool_ids.includes(toolId))
  return (
    <div style={{ marginTop: 32 }}>
      <Kicker>使っているタスク / Used by</Kicker>
      <div className="row" style={{ marginTop: 8, flexWrap: 'wrap', fontSize: 13 }}>
        {users.length === 0
          ? 'このツールを使うエージェントはありません。'
          : users.map((u) => <Link key={u.id} to={`/tasks/${u.id}`}>🧠 {u.name}</Link>)}
      </div>
    </div>
  )
}

/** AIにツールを作ってもらう（ai_creator.generate_tool の SSE を出す）。 */
function Creator({ onCreated }: { onCreated: (id: string) => void }) {
  const [prompt, setPrompt] = useState('')
  const [log, setLog] = useState<string[]>([])
  const [code, setCode] = useState('')
  const [toolName, setToolName] = useState('')
  const [description, setDescription] = useState('')
  const [busy, setBusy] = useState(false)
  const abort = useRef<AbortController | null>(null)

  useEffect(() => () => abort.current?.abort(), [])

  async function generate() {
    setBusy(true)
    setLog([])
    setCode('')
    abort.current = new AbortController()
    let settled = false                    // コードか「ツール化に向かない」が届いたか
    try {
      await streamPost('/tools/generate', { prompt }, (e) => {
        if (e.type === 'error') {
          settled = true
          setLog((prev) => [...prev, `エラー: ${String(e.message)}`])
          return
        }
        if (e.type === 'final') {
          // 3回とも形式に合わずに終わった場合、黙って止まらないようにする
          if (!settled) {
            setLog((prev) => [...prev, '失敗: 決められた形式の回答が得られませんでした。'
              + '依頼の書き方を変えるか、別のモデルで試してください。'])
          }
          return
        }
        const turn = e.turn ? `#${e.turn} ` : ''
        if (e.code) {
          settled = true
          setCode(String(e.code))
          setToolName(String(e.tool_name ?? ''))
          setDescription(String(e.description ?? ''))
          setLog((prev) => [...prev, `${turn}コードを生成しました`])
        } else if (e.not_suitable) {
          settled = true
          setLog((prev) => [...prev, `${turn}ツール化に向きません: ${String(e.not_suitable)}`])
        } else if (e.raw) {
          setLog((prev) => [...prev, `${turn}${String(e.raw).slice(0, 200)}`])
        }
      }, abort.current.signal)
    } catch (e) {
      setLog((prev) => [...prev, `失敗: ${e instanceof Error ? e.message : String(e)}`])
    } finally {
      setBusy(false)
    }
  }

  return (
    <div>
      <Kicker>AI にツールを作ってもらう</Kicker>
      <div className="form-grid" style={{ marginTop: 8 }}>
        <div className="field">
          <textarea
            className="input" rows={3} value={prompt}
            placeholder="例: 日経平均の終値を取得して表示する"
            onChange={(e) => setPrompt(e.target.value)}
          />
        </div>
        <div className="row">
          <button className="btn btn-primary" onClick={() => void generate()} disabled={!prompt.trim() || busy}>
            <Sparkles size={13} style={{ marginRight: 6 }} />
            {busy ? '生成中…' : 'コードを生成'}
          </button>
          {busy && <button className="btn btn-secondary" onClick={() => abort.current?.abort()}>中止</button>}
        </div>
        {log.length > 0 && (
          <div className="obs">
            <div className="obs-head"><span>generator</span></div>
            <div className="obs-body open">{log.join('\n')}</div>
          </div>
        )}
        {code && (
          <ToolEditor
            tool={{
              id: '', name: toolName || '新しいツール', description,
              code, status: 'draft', created_at: '', updated_at: '',
            }}
            onCreated={onCreated}
          />
        )}
      </div>
    </div>
  )
}

function ToolEditor({
  tool, onDeleted, onCreated,
}: {
  tool: Tool
  onDeleted?: () => void
  onCreated?: (id: string) => void
}) {
  const invalidate = useInvalidate()
  const [name, setName] = useState(tool.name)
  const [description, setDescription] = useState(tool.description)
  const [code, setCode] = useState(tool.code)
  const [network, setNetwork] = useState(false)
  const [result, setResult] = useState<{ status: string; stdout: string; stderr: string } | null>(null)
  const [busy, setBusy] = useState(false)
  const [fixing, setFixing] = useState(false)
  const [fixNote, setFixNote] = useState('')

  useEffect(() => {
    setName(tool.name)
    setDescription(tool.description)
    setCode(tool.code)
    setResult(null)
  }, [tool.id, tool.code])                            // eslint-disable-line react-hooks/exhaustive-deps

  async function preview() {
    setBusy(true)
    try {
      setResult(await api.preview({ code, network }))
    } finally {
      setBusy(false)
      // 初回のプレビューでイメージが作られるので、サイドバーの状態を取り直す
      invalidate(keys.meta)
    }
  }

  async function fix() {
    if (!result) return
    setFixing(true)
    setFixNote('')
    let fixed = false
    try {
      await streamPost('/tools/fix', {
        code, stdout: result.stdout, stderr: result.stderr, original_prompt: description,
      }, (e) => {
        if (e.type === 'error') {
          setFixNote(`修正に失敗しました: ${String(e.message)}`)
          return
        }
        // ai_creator.fix_code が返すキーは fixed_code（以前は code を見ていて反映されなかった）
        if (e.fixed_code) {
          fixed = true
          setCode(String(e.fixed_code))
          setResult(null)
          setFixNote(`修正しました${e.fix_summary ? `: ${String(e.fix_summary)}` : ''}。もう一度プレビュー実行してください。`)
        }
        if (e.type === 'final' && !fixed) {
          setFixNote((prev) => prev || '修正案が得られませんでした。')
        }
      })
    } catch (e) {
      setFixNote(`修正に失敗しました: ${e instanceof Error ? e.message : String(e)}`)
    } finally {
      setFixing(false)
    }
  }

  async function save(status: 'draft' | 'verified') {
    if (!tool.id) {
      const created = await api.tools.create({ name, description, code, status })
      invalidate(keys.tools)
      onCreated?.(created.id)
      return
    }
    await api.tools.update(tool.id, { name, description, code, status })
    invalidate(keys.tools)
  }

  return (
    <div style={tool.id ? undefined : { marginTop: 20, borderTop: '2px solid var(--color-divider)', paddingTop: 16 }}>
      <div className="row" style={{ justifyContent: 'space-between' }}>
        <Kicker>{tool.id ? 'ツールを編集' : '生成されたコード'}</Kicker>
        {tool.id && <StatusTag status={tool.status} />}
      </div>
      <div className="form-grid" style={{ marginTop: 8 }}>
        <div className="field">
          <label htmlFor="tool-name">名前</label>
          <input id="tool-name" className="input" value={name} onChange={(e) => setName(e.target.value)} />
        </div>
        <div className="field">
          <label htmlFor="tool-desc">説明</label>
          <input id="tool-desc" className="input" value={description} onChange={(e) => setDescription(e.target.value)} />
        </div>
        <div className="field">
          <label htmlFor="tool-code">コード</label>
          <textarea id="tool-code" className="input" rows={14} value={code} onChange={(e) => setCode(e.target.value)} />
        </div>
        <div className="row">
          <label className="row" style={{ gap: 6, fontSize: 12 }}>
            <input type="checkbox" checked={network} onChange={(e) => setNetwork(e.target.checked)} />
            ネットワークを許可して実行
          </label>
          <button className="btn btn-secondary" onClick={() => void preview()} disabled={busy}>
            <Play size={13} style={{ marginRight: 6 }} />
            {busy ? '実行中…' : 'プレビュー実行'}
          </button>
          {result?.status === 'error' && (
            <button className="btn btn-secondary" onClick={() => void fix()} disabled={fixing}>
              <Wrench size={13} style={{ marginRight: 6 }} />
              {fixing ? '修正中…' : 'AIに修正させる'}
            </button>
          )}
          <div style={{ flex: 1 }} />
          <button className="btn btn-secondary" onClick={() => void save('draft')}>下書き保存</button>
          <button className="btn btn-primary" onClick={() => void save('verified')}>検証済みとして保存</button>
          {tool.id && (
            <button
              className="btn btn-ghost btn-sm"
              onClick={async () => {
                await api.tools.remove(tool.id)
                invalidate(keys.tools)
                onDeleted?.()
              }}
            >
              <Trash2 size={12} />
            </button>
          )}
        </div>

        {fixNote && <div className="notice">{fixNote}</div>}

        {result && (
          <div className="obs">
            <div className="obs-head">
              <span>preview</span>
              <Tag kind={result.status === 'done' ? 'neutral' : 'accent'}>
                {result.status === 'done' ? '成功' : 'エラー'}
              </Tag>
            </div>
            <div className="obs-body open">{result.stdout || result.stderr || '(出力なし)'}</div>
          </div>
        )}
      </div>
    </div>
  )
}
