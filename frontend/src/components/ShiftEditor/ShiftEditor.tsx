import { WEEKDAYS, type ShiftTimes, type Weekday } from "../../api/profile"
import { dayName } from "../../lib/format/format"
import { setOverride } from "../../lib/shifts/shifts"
import styles from "./ShiftEditor.module.css"

type Props = {
  label: string
  times: ShiftTimes
  onChange: (times: ShiftTimes) => void
}

export default function ShiftEditor({ label, times, onChange }: Props) {
  const changed = WEEKDAYS.filter((day) => times.overrides[day] !== undefined)
  const usual = WEEKDAYS.filter((day) => times.overrides[day] === undefined)

  return (
    <ul className={`card ${styles.rows}`}>
      <li className={styles.row}>
        <span>Usual Start</span>
        <input
          className={styles.time}
          type="time"
          aria-label={`${label}: Usual start`}
          value={times.default}
          onChange={(event) =>
            onChange({ ...times, default: event.target.value })
          }
        />
      </li>

      {changed.map((day) => (
        <li key={day} className={styles.row}>
          <span>{dayName(day)}</span>
          <span className={styles.end}>
            <input
              className={styles.time}
              type="time"
              aria-label={`${label}: ${dayName(day)}`}
              value={times.overrides[day]}
              onChange={(event) =>
                onChange(setOverride(times, day, event.target.value))
              }
            />
            <button
              className={styles.remove}
              aria-label={`Remove ${dayName(day)}`}
              onClick={() => onChange(setOverride(times, day, undefined))}
            >
              ✕
            </button>
          </span>
        </li>
      ))}

      {usual.length > 0 && (
        <li className={styles.row}>
          <select
            className={styles.add}
            aria-label={`${label}: add a day with a different start`}
            value=""
            onChange={(event) =>
              onChange(
                setOverride(
                  times,
                  event.target.value as Weekday,
                  times.default,
                ),
              )
            }
          >
            <option value="" disabled>
              + Different start on...
            </option>
            {usual.map((day) => (
              <option key={day} value={day}>
                {dayName(day)}
              </option>
            ))}
          </select>
        </li>
      )}
    </ul>
  )
}
