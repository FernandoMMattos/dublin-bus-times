import { useCallback, useEffect, useState } from "react"
import { getMe, signOut as endSession, type Me } from "../api/auth/auth"

export type Session =
  | { status: "checking" }
  | { status: "signedOut" }
  | { status: "signedIn"; me: Me }

const SIGNED_OUT: Session = { status: "signedOut" }

export function useSession() {
  const [session, setSession] = useState<Session>({ status: "checking" })

  useEffect(() => {
    let current = true
    getMe()
      .catch(() => null)
      .then((me) => {
        if (!current) return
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

  return { session, signIn, signOut, markSignedOut }
}
