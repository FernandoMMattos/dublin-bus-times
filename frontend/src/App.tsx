import { useState } from "react";
import { clearToken, loadToken, saveToken } from "./lib/token";
import Login from "./components/Login/Login";

export default function App() {
  const [token, setToken] = useState(loadToken)

  function signIn(newToken: string) {
    saveToken(newToken)
    setToken(newToken)
  }

  function signOut() {
    clearToken()
    setToken(null)
  }

  return (
    <main className="page">
      <h1>My week</h1>
      {token ? (
        <>
          <p className="hint">Signed in. The week planner arrives in part 2.</p>
          <button className="link" onClick={signOut}>
            Sign out
          </button>
        </>
      ) : (
        <Login onSignIn={signIn} />
      )}
    </main>
  )
}