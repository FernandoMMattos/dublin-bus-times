import { useCallback } from "react"
import { usePage, type Page } from "./hooks/usePage/usePage"
import { useSession } from "./hooks/useSession"
import { useToast } from "./hooks/useToast"
import WeekPlanner from "./components/WeekPlanner/WeekPlanner"
import TripsPage from "./components/TripsPage/TripsPage"
import PageTabs from "./components/PageTabs/PageTabs"
import Toast from "./components/Toast/Toast"
import { acceptInvite, signInWithPasskey, type Me } from "./api/auth/auth"
import PasskeyCard from "./components/PasskeyCard/PasskeyCard"

const TITLES: Record<Page, string> = {
  week: "My week",
  trips: "My trips",
  invite: "Welcome",
}

export default function App() {
  const { session, signIn, signOut, markSignedOut } = useSession()
  const { toast, showToast } = useToast()
  const { page, invite } = usePage()

  const handleUnauthorized = useCallback(() => {
    markSignedOut()
    showToast("You were signed out. Sign in again.")
  }, [markSignedOut, showToast])

  async function handleSignOut() {
    try {
      await signOut()
    } catch {
      showToast("Couldn't sign out. Try again.")
    }
  }

  function handleInviteAccepted(me: Me) {
    window.location.replace("#week")
    signIn(me)
  }

  return (
    <main className="page">
      <h1>{TITLES[page]}</h1>
      {page === "invite" ? (
        <>
          <PasskeyCard
            title="Create your passkey"
            hint="You'll sign in with Face ID or your fingerprint, so there's no password to remember. The passkey stays on your phone."
            action="Create passkey"
            runPasskey={() => acceptInvite(invite)}
            onSignedIn={handleInviteAccepted}
          />
          <a className="link" href="#week">
            I already have a passkey
          </a>
        </>
      ) : session.status === "signedIn" ? (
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
          <button className="link" onClick={handleSignOut}>
            Sign <output></output>
          </button>
        </>
      ) : session.status === "signedOut" ? (
        <PasskeyCard
          title="Sign in"
          hint="Use the passkey you made from your invite link."
          action="Sign in with passkey"
          runPasskey={signInWithPasskey}
          onSignedIn={signIn}
        />
      ) : null}
      <Toast message={toast.message} visible={toast.visible} />
    </main>
  )
}
