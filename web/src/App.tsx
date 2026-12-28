// src/App.tsx — ルーティングと ⌘K のグローバルハンドラ。

import { useEffect, useState } from 'react'
import { Navigate, Route, Routes } from 'react-router-dom'

import { pageTitle } from './brand'
import { Launcher } from './components/Launcher'
import { Shell } from './components/Shell'
import { HelpPage } from './pages/Help'
import { NewTaskPage } from './pages/NewTask'
import { RunDetailPage } from './pages/RunDetail'
import { RunsPage } from './pages/Runs'
import { SchedulesPage } from './pages/Schedules'
import { SettingsPage } from './pages/Settings'
import { TaskDetailPage } from './pages/TaskDetail'
import { TasksPage } from './pages/Tasks'
import { LibraryRedirect, ToolDetailPage } from './pages/ToolDetail'

export function App() {
  const [launcherOpen, setLauncherOpen] = useState(false)

  // タブのタイトルもサービス名で出す。index.html にも書いてあるが、
  // 名前の定義箇所を brand.ts 1つに寄せるためここで上書きする
  useEffect(() => {
    document.title = pageTitle()
  }, [])

  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault()
        setLauncherOpen(true)
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [])

  return (
    <>
      <Shell>
        <Routes>
          <Route path="/" element={<Navigate to="/tasks" replace />} />
          <Route path="/tasks" element={<TasksPage onOpenLauncher={() => setLauncherOpen(true)} />} />
          {/* :taskId より前に置く。後ろだと "new" がIDとして解釈される */}
          <Route path="/tasks/new" element={<NewTaskPage />} />
          <Route path="/tasks/new/agent" element={<TaskDetailPage isNew />} />
          <Route path="/tasks/new/tool" element={<ToolDetailPage isNew />} />
          <Route path="/tasks/tools/:toolId" element={<ToolDetailPage />} />
          <Route path="/tasks/:taskId" element={<TaskDetailPage />} />
          <Route path="/runs" element={<RunsPage />} />
          <Route path="/runs/:execId" element={<RunDetailPage />} />
          {/* 以前のブックマーク用。画面は「タスク」にまとめた */}
          <Route path="/library" element={<LibraryRedirect />} />
          <Route path="/schedules" element={<SchedulesPage />} />
          <Route path="/settings" element={<Navigate to="/settings/models" replace />} />
          <Route path="/settings/:section" element={<SettingsPage />} />
          <Route path="/help" element={<Navigate to="/help/about" replace />} />
          <Route path="/help/:topic" element={<HelpPage />} />
          <Route path="*" element={<Navigate to="/tasks" replace />} />
        </Routes>
      </Shell>
      <Launcher open={launcherOpen} onClose={() => setLauncherOpen(false)} />
    </>
  )
}
