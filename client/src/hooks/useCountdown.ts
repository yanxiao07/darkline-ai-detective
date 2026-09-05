import { useEffect, useState } from 'react'

export function formatRemaining(milliseconds: number): string {
  const remaining = Math.max(0, milliseconds)
  const minutes = Math.floor(remaining / 60000)
  const seconds = Math.floor((remaining % 60000) / 1000)
  return String(minutes) + ':' + String(seconds).padStart(2, '0')
}

export function useCountdown(deadline: number | null): number {
  const [now, setNow] = useState(() => Date.now())

  useEffect(() => {
    if (!deadline) return undefined
    const timer = window.setInterval(() => setNow(Date.now()), 1000)
    return () => window.clearInterval(timer)
  }, [deadline])

  return deadline ? Math.max(0, deadline - now) : 0
}
