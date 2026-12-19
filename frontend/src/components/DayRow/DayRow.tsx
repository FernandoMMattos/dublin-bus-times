import type { DayPlan } from "../../api/schedule"
import { isoDate, shortDate, weekdayName } from "../../lib/dates/dates"
import ShiftPicker from "../ShiftPicker/ShiftPicker"
import styles from "./DayRow.module.css"

type Props = {
  day: Date
  isToday: boolean
  plan: DayPlan | undefined
  onChange: (plan: DayPlan) => void
}

export default function DayRow({ day, isToday, plan, onChange }: Props) {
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
    </li>
  )
}
