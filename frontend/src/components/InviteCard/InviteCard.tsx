import { useState, type SubmitEvent } from "react"
import { makeInvite, type Invite } from "../../api/auth/auth"
import { ConflictError, UnauthorizedError } from "../../api/client/client"
import styles from "./InviteCard.module.css"
import { userIdFrom } from "../../lib/users/users"

async function inviteFor(userId: string): Promise<Invite | null> {
  try {
    return await makeInvite(userId)
  } catch (error) {
    if (!(error instanceof ConflictError)) throw error
    const newPhone = window.confirm(
      `${userId} already has an account. Make a link that adds a passkey to it, for a new phone?`,
    )
    return newPhone ? makeInvite(userId, true) : null
  }
}

type Props = {
  onUnauthorized: () => void
  showToast: (message: string) => void
}

export default function InviteCard({ onUnauthorized, showToast }: Props) {
  const [typed, setTyped] = useState("")
  const [invite, setInvite] = useState<Invite | null>(null)
  const [busy, setBusy] = useState(false)

  const userId = userIdFrom(typed)

  async function make(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault()
    if (userId === null) return
    setBusy(true)
    try {
      setInvite(await inviteFor(userId))
    } catch (error) {
      if (error instanceof UnauthorizedError) return onUnauthorized()
      showToast("Couldn't make a link. Try again.")
    } finally {
      setBusy(false)
    }
  }

  async function copyLink(link: string) {
    try {
      await navigator.clipboard.writeText(link)
      showToast("Copied")
    } catch {
      showToast("Couldn't copy. Select the link and copy it.")
    }
  }

  function startAgain() {
    setInvite(null)
    setTyped("")
  }

  if (invite) {
    return (
      <div className={`card ${styles.card}`}>
        <p className="hint">
          Send this to {invite.user_id} privately, never in a group chat. It
          works once, within 7 days, and whoever opens it first gets the
          account.
        </p>
        <code className={styles.link}>{invite.link}</code>
        <button className="primary" onClick={() => copyLink(invite.link)}>
          Copy link
        </button>
        <button className={styles.again} onClick={startAgain}>
          Invite someone else
        </button>
      </div>
    )
  }

  return (
    <form className={`card ${styles.card}`} onSubmit={make}>
      <div className={styles.row}>
        <input
          className={styles.input}
          aria-label="Their user ID"
          autoCapitalize="none"
          autoComplete="off"
          autoCorrect="off"
          spellCheck={false}
          placeholder="anna"
          value={typed}
          onChange={(event) => setTyped(event.target.value)}
        />
        <button className={styles.make} disabled={userId === null || busy}>
          {busy ? "Making..." : "Make link"}
        </button>
      </div>
      <p
        className={`hint ${styles.hint} ${typed && userId === null ? styles.bad : ""}`}
      >
        Their user ID: lowercase letters, numbers and dashes. It can't be
        changed later. For someone's new phone, type their ID.
      </p>
    </form>
  )
}
