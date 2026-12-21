import { useEffect, useState } from "react"
import { UnauthorizedError } from "../../api/client/client"
import { getTopic, makeTopic, sendTestAlert } from "../../api/ntfy/ntfy"
import styles from "./Notifications.module.css"

const NTFY_APP = "https://apps.apple.com/app/ntfy/id1625396347"

type Status = "loading" | "ready" | "failed"

type Busy = "topic" | "test" | null

type Props = {
  onUnauthorized: () => void
  showToast: (message: string) => void
}

export default function Notifications({ onUnauthorized, showToast }: Props) {
  const [status, setStatus] = useState<Status>("loading")
  const [attempt, setAttempt] = useState(0)
  const [topic, setTopic] = useState<string | null>(null)
  const [busy, setBusy] = useState<Busy>(null)

  useEffect(() => {
    let ignore = false
    async function load() {
      try {
        const topic = await getTopic()
        if (ignore) return
        setTopic(topic)
        setStatus("ready")
      } catch (error) {
        if (ignore) return
        if (error instanceof UnauthorizedError) onUnauthorized()
        else setStatus("failed")
      }
    }

    load()
    return () => {
      ignore = true
    }
  }, [attempt, onUnauthorized])

  function retry() {
    setStatus("loading")
    setAttempt((attempt) => attempt + 1)
  }

  async function newTopic() {
    setBusy("topic")
    try {
      setTopic(await makeTopic())
    } catch (error) {
      if (error instanceof UnauthorizedError) return onUnauthorized()
      showToast("Couldn't make a topic. Try again.")
    } finally {
      setBusy(null)
    }
  }

  function replaceTopic() {
    const sure = window.confirm(
      "Make a new topic? The old one stops getting alerts, so you'll need to subscribe to the new one in ntfy.",
    )
    if (sure) newTopic()
  }

  async function sendTest() {
    setBusy("test")
    try {
      await sendTestAlert()
      showToast("Sent. Check your phone.")
    } catch (error) {
      if (error instanceof UnauthorizedError) return onUnauthorized()
      showToast("Couldn't send the test. Try again.")
    } finally {
      setBusy(null)
    }
  }

  async function copyTopic() {
    if (!topic) return
    try {
      await navigator.clipboard.writeText(topic)
      showToast("Copied")
    } catch {
      showToast("Couldn't copy. Select the topic and copy it.")
    }
  }

  if (status === "loading") {
    return (
      <div className={`card ${styles.card}`}>
        <p className="hint">Loading...</p>
      </div>
    )
  }

  if (status === "failed") {
    return (
      <div className={`card ${styles.card}`}>
        <p className="hint">Couldn't load your notifications.</p>
        <button className={styles.retry} onClick={retry}>
          Try again
        </button>
      </div>
    )
  }

  if (!topic) {
    return (
      <div className={`card ${styles.card}`}>
        <p className="hint">
          If a delay changes when you need to leave, your phone gets a
          notification. It comes through ntfy, a free app.
        </p>
        <button
          className={`primary ${styles.turnOn}`}
          disabled={busy !== null}
          onClick={newTopic}
        >
          {busy === "topic" ? "Turning on..." : "Turn on notifications"}
        </button>
      </div>
    )
  }

  return (
    <div className={`card ${styles.card}`}>
      <ol className={styles.steps}>
        <li>
          Get <a href={NTFY_APP}>ntfy from the App Store</a>.
        </li>
        <li>
          In ntfy, tap <strong>+</strong>, paste this topic and tap{" "}
          <strong>Subscribe</strong>.
          <code className={styles.topic}>{topic}</code>
          <button className={styles.copy} onClick={copyTopic}>
            Copy topic
          </button>
        </li>
        <li>
          Check it works.
          <button
            className={`primary ${styles.test}`}
            disabled={busy !== null}
            onClick={sendTest}
          >
            {busy === "test" ? "Sending..." : "Send a test alert"}
          </button>
        </li>
      </ol>
      <p className={styles.warning}>
        Anyone who knows your topic can read your alerts, so keep it to
        yourself.
      </p>
      <button
        className={styles.replace}
        disabled={busy !== null}
        onClick={replaceTopic}
      >
        {busy === "topic" ? "Making a new topic..." : "Make a new topic"}
      </button>
    </div>
  )
}
