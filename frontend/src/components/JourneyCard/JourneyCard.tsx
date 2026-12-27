import type { Journey } from "../../api/profile"
import type { StopsById } from "../../api/stops"
import { stopLabel } from "../../lib/format/format"
import styles from "./JourneyCard.module.css"

type Props = {
  journey: Journey
  stops: StopsById
  onEdit?: () => void
}

export default function JourneyCard({ journey, stops, onEdit }: Props) {
  const minutes = [
    `${journey.minutes_to_stop} min to the stop`,
    `${journey.minutes_from_stop} min from the stop`,
  ]

  if (journey.buffer_minutes > 0) {
    minutes.push(`${journey.buffer_minutes} min spare`)
  }

  if (!journey.live) {
    minutes.push("no live updates")
  }

  return (
    <li className={`card ${styles.journey}`}>
      <div className={styles.top}>
        <h3 className={styles.label}>{journey.label}</h3>
        {onEdit && (
          <button
            className={styles.edit}
            aria-label={`Edit ${journey.label}`}
            onClick={onEdit}
          >
            Edit
          </button>
        )}
      </div>
      <p className={styles.stops}>
        {stopLabel(stops[journey.board])}
        <span className={styles.arrow} role="img" aria-label="to">
          →
        </span>
        {stopLabel(stops[journey.alight])}
      </p>
      <p className="hint">{minutes.join(" · ")}</p>
    </li>
  )
}
