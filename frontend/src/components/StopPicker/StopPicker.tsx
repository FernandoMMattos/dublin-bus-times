import { useState } from "react"
import type { Stop, StopsById } from "../../api/stops"
import { useStopSearch } from "../../hooks/useStopSearch"
import { servicesLabel, stopLabel } from "../../lib/format/format"
import styles from "./StopPicker.module.css"

type Props = {
  label: string
  stopId: string
  stops: StopsById
  onPick: (stop: Stop) => void
}

export default function StopPicker({ label, stopId, stops, onPick }: Props) {
  const [changing, setChanging] = useState(stopId === "")
  const [text, setText] = useState("")
  const search = useStopSearch(changing ? text : "")

  function pick(stop: Stop) {
    onPick(stop)
    setChanging(false)
    setText("")
  }

  function cancel() {
    setChanging(false)
    setText("")
  }

  if (!changing) {
    return (
      <div className={styles.picker}>
        <span className={styles.label}>{label}</span>
        <div className={styles.picked}>
          <span>{stopLabel(stops[stopId])}</span>
          <button
            className={styles.change}
            aria-label={`Change ${label.toLowerCase()}`}
            onClick={() => setChanging(true)}
          >
            Change
          </button>
        </div>
      </div>
    )
  }

  return (
    <div className={styles.picker}>
      <span className={styles.label}>{label}</span>
      <input
        className={styles.search}
        type="search"
        enterKeyHint="search"
        autoComplete="off"
        autoFocus={stopId !== ""}
        aria-label={`${label}: stop name or number`}
        placeholder="Stop name or number"
        value={text}
        onChange={(event) => setText(event.target.value)}
      />

      {search.status === "searching" && (
        <p className={`hint ${styles.status}`}>Searching...</p>
      )}
      {search.status === "failed" && (
        <p className={`hint ${styles.status}`}>Couldn't search. Try again.</p>
      )}
      {search.status === "done" && search.stops.length === 0 && (
        <p className={`hint ${styles.status}`}>No stops found.</p>
      )}
      {search.status === "done" && search.stops.length > 0 && (
        <ul className={styles.results}>
          {search.stops.map((stop) => (
            <li key={stop.id}>
              <button className={styles.result} onClick={() => pick(stop)}>
                {stopLabel(stop)}
                <span className={styles.serves}>
                  {servicesLabel(stop.serves)}
                </span>
              </button>
            </li>
          ))}
        </ul>
      )}

      {stopId !== "" && (
        <button className={styles.cancel} onClick={cancel}>
          Cancel
        </button>
      )}
    </div>
  )
}
