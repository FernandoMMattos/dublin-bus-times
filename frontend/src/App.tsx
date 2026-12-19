import { useCallback } from "react"
import { usePage } from "./hooks/usePage"
import { useSession } from "./hooks/useSession"
import { useToast } from "./hooks/useToast"
import WeekPlanner from "./components/WeekPlanner/WeekPlanner"
import TripsPage from "./components/TripsPage/TripsPage"
import PageTabs from "./components/PageTabs/PageTabs"
import Login from "./components/Login/Login"
import Toast from "./components/Toast/Toast"

export default function App() {
  const { signedIn, signIn, signOut } = useSession()
  const { toast, showToast } = useToast()
  const page = usePage()

  const handleUnauthorized = useCallback(() => {
    signOut()
    showToast("That token didn't work")
  }, [signOut, showToast])

  return (
    <main className="page">
      <h1>{page === "trips" ? "My trips" : "My week"}</h1>
      {signedIn ? (
        <>
          <PageTabs current={page} />
          <div hidden={page !== "week"}>
            <WeekPlanner
              onUnauthorized={handleUnauthorized}
              showToast={showToast}
            />
          </div>
          <div hidden={page !== "trips"}>
            <TripsPage
              onUnauthorized={handleUnauthorized}
              showToast={showToast}
            />
          </div>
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
