import { useCallback, useRef, useState } from "react"

const VISIBLE_MS = 2000

export function useToast() {
  const [toast, setToast] = useState({ message: "", visible: false })
  const timer = useRef<number | undefined>(undefined)

  const showToast = useCallback((message: string) => {
    setToast({ message, visible: true })
    window.clearTimeout(timer.current)
    timer.current = window.setTimeout(
      () => setToast({ message, visible: false }),
      VISIBLE_MS,
    )
  }, [])

  return { toast, showToast }
}
