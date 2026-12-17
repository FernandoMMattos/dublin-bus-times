import type { DayPlan } from "../../api/schedule"
import styles from "./ShiftPicker.module.css"

const OPTIONS: { value: DayPlan; label: string }[] = [
  { value: "morning", label: "Morning" },
  { value: "evening", label: "Evening" },
  { value: "off", label: "Off" },
]

type Props = {
  name: string
  label: string
  value: DayPlan | undefined
  onChange: (plan: DayPlan) => void
}

export default function ShiftPicker({ name, label, value, onChange }: Props) {
  return (
    <div className={styles.picker} role="radiogroup" aria-label={label}>
      <span className={styles.thumb} />
      {OPTIONS.map((option) => (
        <label key={option.value}>
          <input
            type="radio"
            name={name}
            value={option.value}
            checked={option.value === value}
            onChange={() => onChange(option.value)}
          />
          {option.label}
        </label>
      ))}
    </div>
  )
}
