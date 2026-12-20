import { useEffect, useState } from "react"
import { UnauthorizedError } from "../../api/client/client"
import {
  getProfile,
  saveProfile,
  stopIds,
  type Journey,
  type Profile,
  type Shift,
  type ShiftTimes,
} from "../../api/profile"
import { getStops, type Stop, type StopsById } from "../../api/stops"
import { allTimesSet, tidyProfile } from "../../lib/shifts/shifts"
import JourneyCard from "../JourneyCard/JourneyCard"
import ShiftEditor from "../ShiftEditor/ShiftEditor"
import JourneyEditor from "../JourneyEditor/JourneyEditor"
import styles from "./TripsPage.module.css"

type Status = "loading" | "ready" | "saving" | "failed"

type Editing = number | "new" | null

const MAX_JOURNEYS = 10

const SHIFTS: { shift: Shift; label: string }[] = [
  { shift: "morning", label: "Morning shift" },
  { shift: "evening", label: "Evening shift" },
]

const NEW_PROFILE: Profile = {
  shifts: {
    morning: { default: "07:00", overrides: {} },
    evening: { default: "14:00", overrides: {} },
  },
  journeys: [],
  shortcuts: {},
}

type Props = {
  onUnauthorized: () => void
  showToast: (message: string) => void
}

export default function TripsPage({ onUnauthorized, showToast }: Props) {
  const [status, setStatus] = useState<Status>("loading")
  const [attempt, setAttempt] = useState(0)
  const [saved, setSaved] = useState<Profile | null>(null)
  const [draft, setDraft] = useState<Profile | null>(null)
  const [stops, setStops] = useState<StopsById>({})
  const [editing, setEditing] = useState<Editing>(null)

  const hasChanges = JSON.stringify(draft) !== JSON.stringify(saved)

  useEffect(() => {
    let ignore = false
    async function load() {
      try {
        const profile = await getProfile()
        const stops = profile ? await getStops(stopIds(profile)) : {}
        if (ignore) return
        const tidy = profile && tidyProfile(profile)
        setSaved(tidy)
        setDraft(tidy)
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

  function changeShift(shift: Shift, times: ShiftTimes) {
    if (!draft) return
    setDraft({ ...draft, shifts: { ...draft.shifts, [shift]: times } })
  }

  function setUp() {
    setDraft(NEW_PROFILE)
    setEditing("new")
  }

  function addStop(stop: Stop) {
    setStops((stops) => ({ ...stops, [stop.id]: stop }))
  }

  function finishEditing(journey: Journey) {
    if (!draft) return
    const journeys =
      editing === "new"
        ? [...draft.journeys, journey]
        : draft.journeys.map((old, index) =>
            index === editing ? journey : old,
          )
    setDraft({ ...draft, journeys })
    setEditing(null)
  }

  function removeJourney() {
    if (!draft) return
    const journeys = draft.journeys.filter((_, index) => index !== editing)
    setDraft({ ...draft, journeys })
    setEditing(null)
  }

  async function save() {
    if (!draft) return
    setStatus("saving")
    try {
      const profile = tidyProfile(await saveProfile(draft))
      setSaved(profile)
      setDraft(profile)
      showToast("Saved!")
    } catch (error) {
      if (error instanceof UnauthorizedError) return onUnauthorized()
      showToast("Couldn't save. Try again.")
    }
    setStatus("ready")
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

  if (!draft) {
    return (
      <div className={`card ${styles.message}`}>
        <p className="hint">You haven't set up your trips yet.</p>
        <button onClick={setUp}>Set up my trips</button>
      </div>
    )
  }

  return (
    <section>
      <div inert={status === "saving"}>
        {SHIFTS.map(({ shift, label }) => (
          <div key={shift}>
            <h2 className={styles.heading}>{label}</h2>
            <ShiftEditor
              label={label}
              times={draft.shifts[shift]}
              onChange={(times) => changeShift(shift, times)}
            />
          </div>
        ))}

        <h2 className={styles.heading}>Journeys</h2>
        <ul className={styles.journeys}>
          {draft.journeys.map((journey, index) =>
            editing === index ? (
              <JourneyEditor
                key={index}
                journey={journey}
                stops={stops}
                onFoundStop={addStop}
                onDone={finishEditing}
                onCancel={() => setEditing(null)}
                onRemove={draft.journeys.length > 1 ? removeJourney : undefined}
              />
            ) : (
              <JourneyCard
                key={index}
                journey={journey}
                stops={stops}
                onEdit={editing === null ? () => setEditing(index) : undefined}
              />
            ),
          )}

          {editing === "new" && (
            <JourneyEditor
              journey={null}
              stops={stops}
              onFoundStop={addStop}
              onDone={finishEditing}
              onCancel={() => setEditing(null)}
            />
          )}

          {editing === null && draft.journeys.length === 0 && (
            <li className={`hint ${styles.empty}`}>
              Add the bus or Luas you take to work, then save.
            </li>
          )}

          {editing === null && draft.journeys.length < MAX_JOURNEYS && (
            <li>
              <button
                className={`card ${styles.add}`}
                onClick={() => setEditing("new")}
              >
                + Add journey
              </button>
            </li>
          )}
        </ul>
      </div>

      <button
        className="primary"
        disabled={
          !hasChanges ||
          !allTimesSet(draft) ||
          draft.journeys.length === 0 ||
          editing !== null ||
          status !== "ready"
        }
        onClick={save}
      >
        {status === "saving" ? "Saving..." : "Save"}
      </button>
    </section>
  )
}
