/**
 * 暗线 — 前端入口 (React 18)
 * ==========================
 *
 * React 18 并发模式入口，使用 createRoot 挂载应用到 #root。
 * 技术栈: React 18 + React Router v6 + Zustand + Vite + Tailwind CSS
 */
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import App from './App'
import './styles/index.css'
import './styles/workbench.css'

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <App />
  </StrictMode>,
)
