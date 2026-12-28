import { useCallback, useEffect, useState } from "react"
import { getMe, signOut as endSession, type Me } from "../api/auth/auth"
import { getOutage, type Outage } from "../api/status/status"

export type Session =
  | { status: "checking" }
  | { status: "signedOut" }
  | { status: "signedIn"; me: Me }

const SIGNED_OUT: Session = { status: "signedOut" }

export function useSession() {
  const [session, setSession] = useState<Session>({ status: "checking" })
  const [outage, setOutage] = useState<Outage | null>(null)

  useEffect(() => {
    let current = true
    // Both at once, so an outage banner is there from the first screen and
    // nothing jumps down when it arrives.
    Promise.all([
      getMe().catch(() => null),
      getOutage().catch(() => null),
    ]).then(([me, outage]) => {
      if (!current) return
      setOutage(outage)
      setSession(me ? { status: "signedIn", me } : SIGNED_OUT)
    })
    return () => {
      current = false
    }
  }, [])

  const signIn = useCallback((me: Me) => {
    setSession({ status: "signedIn", me })
  }, [])

  const signOut = useCallback(async () => {
    await endSession()
    setSession(SIGNED_OUT)
  }, [])

  const markSignedOut = useCallback(() => setSession(SIGNED_OUT), [])

  return { session, outage, signIn, signOut, markSignedOut }
}
