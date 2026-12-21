import { useState } from "react"
import styles from "./DeleteAccount.module.css"
import { deleteAccount } from "../../api/auth/auth"
import { UnauthorizedError } from "../../api/client/client"

type Props = {
  onUnauthorized: () => void
  onDeleted: () => void
  showToast: (message: string) => void
}

export default function DeleteAccount({
  onUnauthorized,
  onDeleted,
  showToast,
}: Props) {
  const [confirming, setConfirming] = useState(false)
  const [busy, setBusy] = useState(false)

  async function handleDelete() {
    setBusy(true)
    try {
      await deleteAccount()
      onDeleted()
    } catch (error) {
      if (error instanceof UnauthorizedError) return onUnauthorized()
      showToast("Couldn't delete your account. Try again.")
      setBusy(false)
    }
  }

  //One tap only opens the question, so the account can't go by accident.
  if (!confirming) {
    return (
      <button
        className={`card ${styles.open}`}
        onClick={() => setConfirming(true)}
      >
        Delete my account
      </button>
    )
  }

  return (
    <div
      className={`card ${styles.card}`}
      role="group"
      aria-label="Delete account"
    >
      <h2>Delete your account?</h2>
      <p className="hint">
        This deletes your trips, your week and your Shortcut key from the
        server, and signs you out. It can't be undone.
      </p>
      <p className={`hint ${styles.passkey}`}>
        Your passkey stays in your phone's Passwords app. You can delete it
        there.
      </p>
      <button
        className={`primary ${styles.delete}`}
        disabled={busy}
        onClick={handleDelete}
      >
        {busy ? "Deleting..." : "Delete my account"}
      </button>
      <button
        className={styles.cancel}
        disabled={busy}
        onClick={() => setConfirming(false)}
      >
        Cancel
      </button>
    </div>
  )
}
