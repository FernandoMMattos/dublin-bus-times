import { useState } from "react"
import type { Journey } from "../../api/profile"
import type { Stop, StopsById } from "../../api/stops"
import {
  checkJourney,
  NEW_JOURNEY,
  toForm,
  type JourneyForm,
} from "../../lib/journeys/journeys"
import StopPicker from "../StopPicker/StopPicker"
import styles from "./JourneyEditor.module.css"

type MinutesField = "minutes_to_stop" | "minutes_from_stop" | "buffer_minutes"

const MINUTES: { field: MinutesField; label: string }[] = [
  { field: "minutes_to_stop", label: "Walk to the stop" },
  { field: "minutes_from_stop", label: "Walk from the stop" },
  { field: "buffer_minutes", label: "Spare time" },
]

type Props = {
  journey: Journey | null // null: a new journey
  stops: StopsById
  onFoundStop: (stop: Stop) => void
  onDone: (journey: Journey) => void
  onCancel: () => void
  onRemove?: () => void // left out when this is the only journey
}

export default function JourneyEditor({
  journey,
  stops,
  onFoundStop,
  onDone,
  onCancel,
  onRemove,
}: Props) {
  const [form, setForm] = useState(journey ? toForm(journey) : NEW_JOURNEY)
  const checked = checkJourney(form)

  function change<K extends keyof JourneyForm>(
    field: K,
    value: JourneyForm[K],
  ) {
    setForm({ ...form, [field]: value })
  }

  function pick(field: "board" | "alight", stop: Stop) {
    onFoundStop(stop)
    change(field, stop.id)
  }

  function done() {
    if (checked.ok) onDone(checked.journey)
  }

  return (
    <li className={`card ${styles.editor}`}>
      <label className={`${styles.field} ${styles.row}`}>
        <span>Name</span>
        <input
          className={`${styles.input} ${styles.name}`}
          maxLength={40}
          placeholder="Bus, Luas..."
          value={form.label}
          onChange={(event) => change("label", event.target.value)}
        />
      </label>

      <div className={styles.field}>
        <StopPicker
          label="Get on at"
          stopId={form.board}
          stops={stops}
          onPick={(stop) => pick("board", stop)}
        />
      </div>
      <div className={styles.field}>
        <StopPicker
          label="Get off at"
          stopId={form.alight}
          stops={stops}
          onPick={(stop) => pick("alight", stop)}
        />
      </div>

      {MINUTES.map(({ field, label }) => (
        <label key={field} className={`${styles.field} ${styles.row}`}>
          <span>{label}</span>
          <span className={styles.end}>
            <input
              className={`${styles.input} ${styles.minutes}`}
              inputMode="numeric"
              value={form[field]}
              onChange={(event) => change(field, event.target.value)}
            />
            min
          </span>
        </label>
      ))}

      <label className={`${styles.field} ${styles.row}`}>
        <span>
          Live updates
          <span className={styles.note}>Delays and cancellations</span>
        </span>
        <input
          className={styles.check}
          type="checkbox"
          checked={form.live}
          onChange={(event) => change("live", event.target.checked)}
        />
      </label>

      <div className={styles.actions}>
        {onRemove && (
          <button className={styles.remove} onClick={onRemove}>
            Remove
          </button>
        )}
        <button onClick={onCancel}>Cancel</button>
        <button className={styles.done} disabled={!checked.ok} onClick={done}>
          Done
        </button>
      </div>
      {!checked.ok && (
        <p className={`hint ${styles.problem}`}>{checked.problem}</p>
      )}
    </li>
  )
}
