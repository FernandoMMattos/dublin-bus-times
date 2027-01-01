import { useEffect, useState } from "react"
import {
  getAddressStatus,
  makeAddress,
  type AddressStatus,
} from "../../api/inbound/inbound"
import { UnauthorizedError } from "../../api/client/client"
import { lastEmailLabel } from "../../lib/format/format"
import styles from "./ScheduleEmail.module.css"

const SCHEDULE_FROM = "no-reply@bizimply.com"

type Load = "loading" | "ready" | "failed"

type Props = {
  onUnauthorized: () => void
  showToast: (message: string) => void
}

export default function ScheduleEmail({ onUnauthorized, showToast }: Props) {
  const [load, setLoad] = useState<Load>("loading")
  const [attempt, setAttempt] = useState(0)
  const [status, setStatus] = useState<AddressStatus | null>(null)
  // Only set right after making one: the server can't show it again.
  const [newAddress, setNewAddress] = useState("")
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    let ignore = false
    async function loadStatus() {
      try {
        const status = await getAddressStatus()
        if (ignore) return
        setStatus(status)
        setLoad("ready")
      } catch (error) {
        if (ignore) return
        if (error instanceof UnauthorizedError) onUnauthorized()
        else setLoad("failed")
      }
    }

    loadStatus()
    return () => {
      ignore = true
    }
  }, [attempt, onUnauthorized])

  function retry() {
    setLoad("loading")
    setAttempt((attempt) => attempt + 1)
  }

  async function makeNewAddress() {
    setBusy(true)
    try {
      setNewAddress(await makeAddress())
      // A new address starts with nothing come to it yet.
      setStatus({
        has_address: true,
        gmail_link: null,
        last_email_at: null,
        days_changed: null,
      })
    } catch (error) {
      if (error instanceof UnauthorizedError) return onUnauthorized()
      showToast("Couldn't make an address. Try again.")
    } finally {
      setBusy(false)
    }
  }

  function replaceAddress() {
    const sure = window.confirm(
      "Make a new address? The old one stops working, so you'll need to add the new one in Gmail and change your filter.",
    )
    if (sure) makeNewAddress()
  }

  // Gmail's link comes a few seconds after you add the address, so this
  // asks again without the Loading... screen hiding the address.
  async function checkForLink() {
    setBusy(true)
    try {
      const latest = await getAddressStatus()
      setStatus(latest)
      if (!latest.gmail_link) showToast("No link yet. Try again in a minute.")
    } catch (error) {
      if (error instanceof UnauthorizedError) return onUnauthorized()
      showToast("Couldn't check. Try again.")
    } finally {
      setBusy(false)
    }
  }

  async function copyAddress() {
    try {
      await navigator.clipboard.writeText(newAddress)
      showToast("Copied")
    } catch {
      showToast("Couldn't copy. Select the address and copy it.")
    }
  }

  const privacy = (
    <p className={`hint ${styles.note}`}>
      The emails go through CloudMailin, a mail service, on their way here. Only
      each day's start time is kept.
    </p>
  )

  if (load === "loading") {
    return (
      <div className={`card ${styles.card}`}>
        <p className="hint">Loading...</p>
      </div>
    )
  }

  if (load === "failed" || status === null) {
    return (
      <div className={`card ${styles.card}`}>
        <p className="hint">Couldn't load your schedule email.</p>
        <button className={styles.small} onClick={retry}>
          Try again
        </button>
      </div>
    )
  }

  if (!status.has_address) {
    return (
      <div className={`card ${styles.card}`}>
        <p className="hint">
          Forward your weekly schedule email here and your week fills itself in.
          You can still change any day by hand.
        </p>
        <button
          className={`primary ${styles.make}`}
          disabled={busy}
          onClick={makeNewAddress}
        >
          {busy ? "Making your address..." : "Make my address"}
        </button>
        {privacy}
      </div>
    )
  }

  return (
    <div className={`card ${styles.card}`}>
      {newAddress && (
        <>
          <code className={styles.box}>{newAddress}</code>
          <button className={styles.small} onClick={copyAddress}>
            Copy address
          </button>
          <p className={styles.warning}>
            It's only shown once, so add it to Gmail now.
          </p>
        </>
      )}

      {/* The steps stay until the first schedule email comes. */}
      {status.last_email_at === null && (
        <ol className={styles.steps}>
          <li>
            In Gmail on a computer, go to <strong>Settings</strong> →{" "}
            <strong>See all settings</strong> →{" "}
            <strong>Forwarding and POP/IMAP</strong> and click{" "}
            <strong>Add a forwarding address</strong>. Paste your address. Lost
            it? Make a new one below.
          </li>
          <li>
            Gmail sends a link to your address to confirm. It shows up here:
            {status.gmail_link ? (
              <a
                className={`primary ${styles.confirm}`}
                href={status.gmail_link}
                target="_blank"
                rel="noreferrer"
              >
                Confirm in Gmail
              </a>
            ) : (
              <button
                className={styles.small}
                disabled={busy}
                onClick={checkForLink}
              >
                {busy ? "Checking..." : "Check for the link"}
              </button>
            )}
            Open it, and confirm if Google asks. Then reload Gmail's settings
            and leave <strong>Disable forwarding</strong> on, so only the filter
            below forwards anything.
          </li>
          <li>
            In Gmail's search bar, open the search options, put{" "}
            <strong>{SCHEDULE_FROM}</strong> in From and click{" "}
            <strong>Create filter</strong>. Tick <strong>Forward it to</strong>,
            choose your address and click <strong>Create filter</strong>.
            Forwarding by hand won't work: it has to be the filter.
          </li>
        </ol>
      )}

      <p className={styles.status}>
        {lastEmailLabel(status.last_email_at, status.days_changed)}
      </p>
      {privacy}
      <button
        className={styles.replace}
        disabled={busy}
        onClick={replaceAddress}
      >
        Make a new address
      </button>
    </div>
  )
}
