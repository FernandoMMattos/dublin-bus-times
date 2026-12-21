import { useState } from "react"
import { makeShortcutKey } from "../../api/auth/auth"
import { UnauthorizedError } from "../../api/client/client"
import styles from "./ShortcutKey.module.css"

type Props = {
  onUnauthorized: () => void
  showToast: (message: string) => void
}

export default function ShortcutKey({ onUnauthorized, showToast }: Props) {
  const [newKey, setNewKey] = useState("")
  const [busy, setBusy] = useState(false)

  async function makeKey() {
    setBusy(true)
    try {
      setNewKey(await makeShortcutKey())
    } catch (error) {
      if (error instanceof UnauthorizedError) return onUnauthorized()
      showToast("Couldn't make a key. Try again.")
    } finally {
      setBusy(false)
    }
  }

  async function copyKey() {
    try {
      await navigator.clipboard.writeText(newKey)
      showToast("Copied")
    } catch {
      showToast("Couldn't copy. Select the key and copy it.")
    }
  }

  return (
    <div className={`card ${styles.card}`}>
      <p className="hint">
        Your alarm Shortcut uses this key to ask when to leave. It can't see or
        change your trips.
      </p>
      {newKey ? (
        <>
          <code className={styles.key}>{newKey}</code>
          <p className={styles.warning}>
            Paste it into your Shortcut now. It's only shown once.
          </p>
          <button className="primary" onClick={copyKey}>
            Copy key
          </button>
          <button className={styles.done} onClick={() => setNewKey("")}>
            Done
          </button>
        </>
      ) : (
        <>
          <button
            className={`primary ${styles.make}`}
            disabled={busy}
            onClick={makeKey}
          >
            {busy ? "Making a key..." : "Make a new key"}
          </button>
          <p className={`hint ${styles.note}`}>
            A new key turns off the old one.
          </p>
        </>
      )}
    </div>
  )
}
