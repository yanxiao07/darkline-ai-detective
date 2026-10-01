import { useRef } from 'react'
import type { PointerEvent } from 'react'
import { useInvestigationStore } from '../stores/investigationStore'

export function useEvidenceDrag(disabled: boolean) {
  const drag = useRef<{ id: string; clientX: number; clientY: number; x: number; y: number } | null>(null)
  const moved = useRef(false)

  const start = (id: string, event: PointerEvent<HTMLButtonElement>) => {
    moved.current = false
    if (disabled || event.button !== 0) return
    const card = useInvestigationStore.getState().boardClues.find(item => item.clueId === id)
    if (!card) return
    drag.current = { id, clientX: event.clientX, clientY: event.clientY, x: card.x, y: card.y }
    event.currentTarget.setPointerCapture(event.pointerId)
  }

  const move = (event: PointerEvent<HTMLButtonElement>) => {
    const origin = drag.current
    if (!origin) return
    const dx = event.clientX - origin.clientX
    const dy = event.clientY - origin.clientY
    if (Math.abs(dx) + Math.abs(dy) < 5 && !moved.current) return
    moved.current = true
    useInvestigationStore.getState().moveBoardClue(origin.id, Math.max(0, origin.x + dx), Math.max(88, origin.y + dy))
  }

  const end = (event: PointerEvent<HTMLButtonElement>) => {
    if (event.currentTarget.hasPointerCapture(event.pointerId)) event.currentTarget.releasePointerCapture(event.pointerId)
    drag.current = null
  }

  const consumeDrag = () => {
    const wasMoved = moved.current
    moved.current = false
    return wasMoved
  }

  return { start, move, end, consumeDrag }
}
