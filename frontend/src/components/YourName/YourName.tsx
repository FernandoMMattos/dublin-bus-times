import { useState, type ChangeEvent } from "react"
import { saveName, type Me } from "../../api/auth/auth"
import styles from "./YourName.module.css"
import { UnauthorizedError } from "../../api/client/client"

type Props = {
  me: Me
  onSaved: (me: Me) => void
  onUnauthorized: () => void
  showToast: (message: string) => void
}

export default function YourName({
  me,
  onSaved,
  onUnauthorized,
  showToast,
}: Props) {
  const [name, setName] = useState(me.name ?? "")
  const [saving, setSaving] = useState(false)

  const unchanged = name.trim() === (me.name ?? "")

  async function save(event: ChangeEvent<HTMLFormElement>) {
    event.preventDefault()
    setSaving(true)
    try {
      const saved = await saveName(name)
      setName(saved.name ?? "")
      onSaved(saved)
      showToast("Saved")
    } catch (error) {
      if (error instanceof UnauthorizedError) return onUnauthorized()
      showToast("Couldn't save your name. Try again.")
    } finally {
      setSaving(false)
    }
  }

  return (
    <form className={`card ${styles.card}`} onSubmit={save}>
      <div className={styles.row}>
        <input
          className={styles.input}
          aria-label="Your name"
          autoComplete="name"
          maxLength={40}
          placeholder={me.user}
          value={name}
          onChange={(event) => setName(event.target.value)}
        />
        <button className={styles.save} disabled={unchanged || saving}>
          {saving ? "Saving..." : "Save"}
        </button>
      </div>
      <p className={`hint ${styles.hint}`}>
        Shown at the bottom of this tab. Leave it empty to use your user ID,{" "}
        {me.user}.
      </p>
    </form>
  )
}
