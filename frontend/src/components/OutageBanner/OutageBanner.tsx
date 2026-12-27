import { useEffect, useState } from "react"
import { getOutage } from "../../api/status/status"
import { outageLabel } from "../../lib/format/format"
import styles from "./OutageBanner.module.css"

export default function OutageBanner() {
  const [label, setLabel] = useState<string | null>(null)

  useEffect(() => {
    let ignore = false
    async function load() {
      try {
        const outage = await getOutage()
        if (!ignore && outage) setLabel(outageLabel(outage, new Date()))
      } catch {
        // Show nothing: the cards below already say when the server can't be reached.
      }
    }

    load()
    return () => {
      ignore = true
    }
  }, [])

  if (!label) return null
  return (
    <p className={styles.banner} role="status">
      {label}
    </p>
  )
}
