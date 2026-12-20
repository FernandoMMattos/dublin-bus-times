import { useCallback, useEffect, useState } from "react"
import { getMe, signOut as endSession, type Me } from "../api/auth/auth"

export type Session =
  | { status: "checking" }
  | { status: "signedOut" }
  | { status: "signedIn"; user: string }

const SIGNED_OUT: Session = { status: "signedOut" }

export function useSession() {
  const [session, setSession] = useState<Session>({ status: "checking" })

  useEffect(() => {
    let current = true
    getMe()
      .catch(() => null)
      .then((me) => {
        if (!current) return
        setSession(me ? { status: "signedIn", user: me.user } : SIGNED_OUT)
      })
    return () => {
      current = false
    }
  }, [])

  const signIn = useCallback((me: Me) => {
    setSession({ status: "signedIn", user: me.user })
  }, [])

  const signOut = useCallback(async () => {
    await endSession()
    setSession(SIGNED_OUT)
  }, [])

  const markSignedOut = useCallback(() => setSession(SIGNED_OUT), [])

  return { session, signIn, signOut, markSignedOut }
}
