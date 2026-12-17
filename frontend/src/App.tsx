import { useCallback } from "react"
import { useSession } from "./hooks/useSession"
import { useToast } from "./hooks/useToast"
import WeekPlanner from "./components/WeekPlanner/WeekPlanner"
import Login from "./components/Login/Login"
import Toast from "./components/Toast/Toast"

export default function App() {
  const { signedIn, signIn, signOut } = useSession()
  const { toast, showToast } = useToast()

  const handleUnauthorized = useCallback(() => {
    signOut()
    showToast("That token didn't work")
  }, [signOut, showToast])

  return (
    <main className="page">
      <h1>My week</h1>
      {signedIn ? (
        <>
          <WeekPlanner
            onUnauthorized={handleUnauthorized}
            showToast={showToast}
          />
          <button className="link" onClick={signOut}>
            Sign out
          </button>
        </>
      ) : (
        <Login onSignIn={signIn} />
      )}
      <Toast message={toast.message} visible={toast.visible} />
    </main>
  )
}
