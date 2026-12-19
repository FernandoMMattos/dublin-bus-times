import type { Journey } from "../../api/profile"
import type { StopsById } from "../../api/stops"
import { stopLabel } from "../../lib/format"
import styles from "./JourneyCard.module.css"

type Props = {
  journey: Journey
  stops: StopsById
}

export default function JourneyCard({ journey, stops }: Props) {
  const minutes = [
    `${journey.minutes_to_stop} min to the stop`,
    `${journey.minutes_from_stop} min from the stop`,
  ]

  if (journey.buffer_minutes > 0) {
    minutes.push(`${journey.buffer_minutes} min spare`)
  }

  return (
    <li className={`card ${styles.journey}`}>
      <h3 className={styles.label}>{journey.label}</h3>
      <p className={styles.stops}>
        {stopLabel(stops[journey.board])}
        <span className={styles.arrow} aria-label="to">
          →
        </span>
        {stopLabel(stops[journey.alight])}
      </p>
      <p className="hint">{minutes.join(" · ")}</p>
    </li>
  )
}
