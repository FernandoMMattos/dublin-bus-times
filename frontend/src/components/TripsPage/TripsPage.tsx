import { useEffect, useState } from "react"
import {
  getProfile,
  stopIds,
  type Profile,
  type Shift,
} from "../../api/profile"
import styles from "./TripsPage.module.css"
import { getStops, type StopsById } from "../../api/stops"
import { UnauthorizedError } from "../../api/client"
import { shiftSummary } from "../../lib/format"
import JourneyCard from "../JourneyCard/JourneyCard"

type Status = "loading" | "ready" | "failed"

const SHIFTS: { shift: Shift; label: string }[] = [
  { shift: "morning", label: "Morning" },
  { shift: "evening", label: "Evening" },
]

type Props = {
  onUnauthorized: () => void
}

export default function TripsPage({ onUnauthorized }: Props) {
  const [status, setStatus] = useState<Status>("loading")
  const [attempt, setAttempt] = useState(0)
  const [profile, setProfile] = useState<Profile | null>(null)
  const [stops, setStops] = useState<StopsById>({})

  useEffect(() => {
    let ignore = false
    async function load() {
      try {
        const profile = await getProfile()
        const stops = profile ? await getStops(stopIds(profile)) : {}
        if (ignore) return
        setProfile(profile)
        setStops(stops)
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
  }, [attempt, onUnauthorized])

  function retry() {
    setStatus("loading")
    setAttempt(attempt + 1)
  }

  if (status === "loading") return <p className="hint">Loading...</p>

  if (status === "failed") {
    return (
      <div className={`card ${styles.message}`}>
        <p className="hint">Couldn't load your trips.</p>
        <button onClick={retry}>Try again</button>
      </div>
    )
  }

  if (!profile) {
    return (
      <div className={`card ${styles.message}`}>
        <p className="hint">You haven't set up your trips yet.</p>
      </div>
    )
  }

  return (
    <section>
      <h2 className={styles.heading}>Shifts</h2>
      <ul className={`card ${styles.shifts}`}>
        {SHIFTS.map(({ shift, label }) => (
          <li key={shift} className={styles.shift}>
            <span>{label}</span>
            <span className={styles.times}>
              {shiftSummary(profile.shifts[shift])}
            </span>
          </li>
        ))}
      </ul>

      <h2 className={styles.heading}>Journeys</h2>
      <ul className={styles.journeys}>
        {profile.journeys.map((journey, index) => (
          <JourneyCard key={index} journey={journey} stops={stops} />
        ))}
      </ul>
    </section>
  )
}
