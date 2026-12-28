import type { Outage } from "../../api/status/status"
import { useToday } from "../../hooks/useToday"
import { outageLabel } from "../../lib/format/format"
import styles from "./OutageBanner.module.css"

type Props = {
  outage: Outage | null
}

export default function OutageBanner({ outage }: Props) {
  const today = useToday()

  if (!outage) return null
  return (
    <p className={styles.banner} role="status">
      {outageLabel(outage, today)}
    </p>
  )
}
