import { useEffect, useState } from "react"
import styles from "./WeekPlanner.module.css"
import {
  addDays,
  daysOfWeek,
  isoDate,
  mondayOf,
  weekLabel,
} from "../../lib/dates/dates"
import { getDays, saveDays, type DayPlan, type Days } from "../../api/schedule"
import { UnauthorizedError } from "../../api/client/client"
import DayRow from "../DayRow/DayRow"
import { useToday } from "../../hooks/useToday"

type Status = "loading" | "ready" | "saving" | "failed"

type Props = {
  onUnauthorized: () => void
  showToast: (message: string) => void
}

export default function WeekPlanner({ onUnauthorized, showToast }: Props) {
  const today = useToday()
  const [monday, setMonday] = useState(() => mondayOf(today))
  const [status, setStatus] = useState<Status>("loading")
  const [saved, setSaved] = useState<Days>({})
  const [draft, setDraft] = useState<Days>({})

  const changes = Object.fromEntries(
    Object.entries(draft).filter(([day, plan]) => saved[day] !== plan),
  )
  const hasChanges = Object.keys(changes).length > 0

  useEffect(() => {
    let ignore = false
    async function load() {
      try {
        const days = await getDays(monday, addDays(monday, 6))
        if (ignore) return
        setSaved(days)
        setDraft(days)
        setStatus("ready")
      } catch (error) {
        if (ignore) return
        if (error instanceof UnauthorizedError) onUnauthorized()
        else setStatus("failed")
      }
    }

    load()
    return () => {
      ignore = true
    }
  }, [monday, onUnauthorized])

  function moveWeek(count: number) {
    if (hasChanges && !window.confirm("Discard your unsaved changes?")) return
    setDraft(saved)
    setStatus("loading")
    setMonday(addDays(monday, 7 * count))
  }

  function choose(day: Date, plan: DayPlan) {
    setDraft({ ...draft, [isoDate(day)]: plan })
  }

  async function save() {
    setStatus("saving")
    try {
      const days = await saveDays(changes)
      setSaved({ ...saved, ...days })
      showToast("Saved!")
    } catch (error) {
      if (error instanceof UnauthorizedError) return onUnauthorized()
      showToast("Couldn't save. Try again.")
    }
    setStatus("ready")
  }

  return (
    <section>
      <nav className={styles.nav}>
        <button
          className={styles.arrow}
          aria-label="Previous week"
          disabled={status === "saving"}
          onClick={() => moveWeek(-1)}
        >
          ‹
        </button>
        <span className={styles.label}>{weekLabel(monday, today)}</span>
        <button
          className={styles.arrow}
          aria-label="Next week"
          disabled={status === "saving"}
          onClick={() => moveWeek(1)}
        >
          ›
        </button>
      </nav>

      {status === "failed" ? (
        <div className={`card ${styles.failed}`}>
          <p className="hint">Couldn't load this week.</p>
          <button onClick={() => moveWeek(0)}>Try again</button>
        </div>
      ) : (
        <ul
          className={`card ${styles.days} ${status === "loading" ? styles.loading : ""}`}
          inert={status !== "ready"}
        >
          {daysOfWeek(monday).map((day) => (
            <DayRow
              key={isoDate(day)}
              day={day}
              isToday={isoDate(day) === isoDate(today)}
              plan={draft[isoDate(day)]}
              onChange={(plan) => choose(day, plan)}
            />
          ))}
        </ul>
      )}

      <button
        className="primary"
        disabled={!hasChanges || status !== "ready"}
        onClick={save}
      >
        {status === "saving" ? "Saving..." : "Save"}
      </button>
    </section>
  )
}
