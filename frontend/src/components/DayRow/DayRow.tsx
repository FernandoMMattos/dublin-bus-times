import type { DayPlan } from "../../api/schedule"
import type { Preview } from "../../api/plans/plans"
import { isoDate, shortDate, weekdayName } from "../../lib/dates/dates"
import { previewLabel } from "../../lib/format/format"
import ShiftPicker from "../ShiftPicker/ShiftPicker"
import styles from "./DayRow.module.css"

type Props = {
  day: Date
  isToday: boolean
  plan: DayPlan | undefined
  preview?: Preview
  onChange: (plan: DayPlan) => void
}

export default function DayRow({
  day,
  isToday,
  plan,
  preview,
  onChange,
}: Props) {
  return (
    <li className={`${styles.row} ${isToday ? styles.today : ""}`}>
      <div>
        <div className={styles.weekday}>{weekdayName(day)}</div>
        <div className={styles.date}>{shortDate(day)}</div>
      </div>
      <ShiftPicker
        name={isoDate(day)}
        label={weekdayName(day)}
        value={plan}
        onChange={onChange}
      />
      {preview && (
        <p className={`${styles.preview} ${preview.trip ? "" : styles.late}`}>
          {previewLabel(preview)}
        </p>
      )}
    </li>
  )
}
