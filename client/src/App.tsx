/**
 * 暗线 — 路由配置 (React Router v6)
 * ==================================
 *
 * 客户端路由表（SPA 单页应用）：
 * - /                        大厅页（案件列表 + 生成新案件）
 * - /case/:caseId            调查页（浏览器 + 侧栏 + AI工具）
 * - /history                  历史记录页（过往调查记录）
 *
 * React Router v6 使用 <Routes>/<Route> 声明式路由，
 * 通过 useParams() 获取 URL 参数，useNavigate() 编程式导航。
 */
import { BrowserRouter, Routes, Route } from 'react-router-dom'
import { useEffect } from 'react'
import { unlockAudio } from './services/audioManager'
import LobbyPage from './pages/LobbyPage'
import InvestigationPage from './pages/InvestigationPage'
import HistoryPage from './pages/HistoryPage'
import SettingsPage from './pages/SettingsPage'
import EvidenceWallPage from './pages/EvidenceWallPage'
import AtmospherePage from './pages/AtmospherePage'

export default function App() {
  useEffect(() => {
    window.addEventListener('pointerdown', unlockAudio)
    window.addEventListener('keydown', unlockAudio)
    return () => {
      window.removeEventListener('pointerdown', unlockAudio)
      window.removeEventListener('keydown', unlockAudio)
    }
  }, [])
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<LobbyPage />} />
        <Route path="/case/:caseId" element={<InvestigationPage />} />
        <Route path="/case/:caseId/board" element={<EvidenceWallPage />} />
        <Route path="/history" element={<HistoryPage />} />
        <Route path="/settings" element={<SettingsPage />} />
        <Route path="/atmosphere" element={<AtmospherePage />} />
      </Routes>
    </BrowserRouter>
  )
}
