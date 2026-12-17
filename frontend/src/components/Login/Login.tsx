import { useState, type FormEvent } from "react"
import styles from "./Login.module.css"

type Props = {
  onSignIn: (token: string) => void
}

export default function Login({ onSignIn }: Props) {
  const [token, setToken] = useState("")

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    onSignIn(token.trim())
  }

  return (
    <section className={`card ${styles.login}`}>
      <h2>Connect</h2>
      <p className="hint">
        Paste your token from Passwords "Bus alarm server".
      </p>
      <form onSubmit={handleSubmit}>
        <input
          className={styles.input}
          type="password"
          autoComplete="off"
          placeholder="Token"
          required
          value={token}
          onChange={(event) => setToken(event.target.value)}
        />
        <button className="primary" type="submit">
          Continue
        </button>
      </form>
    </section>
  )
}
