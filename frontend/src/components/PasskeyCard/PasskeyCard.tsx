import { useState } from "react"
import {
  passkeyErrorMessage,
  passkeysSupported,
  type Me,
} from "../../api/auth/auth"
import styles from "./PasskeyCard.module.css"

type Props = {
  title: string
  hint: string
  action: string
  runPasskey: () => Promise<Me>
  onSignedIn: (me: Me) => void
}

export default function PasskeyCard({
  title,
  hint,
  action,
  runPasskey,
  onSignedIn,
}: Props) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState("")

  async function handleClick() {
    setBusy(true)
    setError("")
    try {
      onSignedIn(await runPasskey())
    } catch (caught) {
      setError(passkeyErrorMessage(caught))
    } finally {
      setBusy(false)
    }
  }

  if (!passkeysSupported()) {
    return (
      <section className={`card ${styles.card}`}>
        <h2>{title}</h2>
        <p className="hint">
          This browser can't use passkeys. Update your phone, or open this page
          in Safari or Chrome.
        </p>
      </section>
    )
  }

  return (
    <section className={`card ${styles.card}`}>
      <h2>{title}</h2>
      <p className="hint">{hint}</p>
      <button
        className={`primary ${styles.button}`}
        disabled={busy}
        onClick={handleClick}
      >
        {busy ? "Waiting for your passkey" : action}
      </button>
      {error && (
        <p className={styles.error} role="alert">
          {error}
        </p>
      )}
    </section>
  )
}
