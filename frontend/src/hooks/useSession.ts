import { useCallback, useState } from "react"
import { clearToken, loadToken, saveToken } from "../lib/token"

export function useSession() {
  const [signedIn, setSignedIn] = useState(() => loadToken() !== null)

  const signIn = useCallback((token: string) => {
    saveToken(token)
    setSignedIn(true)
  }, [])

  const signOut = useCallback(() => {
    clearToken()
    setSignedIn(false)
  }, [])

  return { signedIn, signIn, signOut }
}
