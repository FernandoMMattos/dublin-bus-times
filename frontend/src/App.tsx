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
import AccountPage from "./components/AccountPage/AccountPage"
import OutageBanner from "./components/OutageBanner/OutageBanner"

const TITLES: Record<Page, string> = {
  week: "My week",
  trips: "My trips",
  account: "Account",
  invite: "Welcome",
}

export default function App() {
  const { session, outage, signIn, signOut, markSignedOut } = useSession()
  const { toast, showToast } = useToast()
  const { page, invite } = usePage()

  const handleUnauthorized = useCallback(() => {
    markSignedOut()
    showToast("You were signed out. Sign in again.")
  }, [markSignedOut, showToast])

  async function handleSignOut() {
    try {
      await signOut()
      // Whoever signs in next starts on their week, not on this tab.
      window.location.replace("#week")
    } catch {
      showToast("Couldn't sign out. Try again.")
    }
  }

  function handleDeleted() {
    window.location.replace("#week")
    markSignedOut()
    showToast("Your account was deleted.")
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

          <p className="footnote">
            Your trips and week will be saved on this app's server. The person
            who invited you runs it and can see what's saved there.
          </p>

          <a className="link" href="#week">
            I already have a passkey
          </a>
        </>
      ) : session.status === "signedIn" ? (
        <>
          <OutageBanner outage={outage} />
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

          {/* Only on screen while open, so a new key is gone once you leave. */}
          {page === "account" && (
            <AccountPage
              me={session.me}
              onNameSaved={signIn}
              onUnauthorized={handleUnauthorized}
              showToast={showToast}
              onSignOut={handleSignOut}
              onDeleted={handleDeleted}
            />
          )}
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
