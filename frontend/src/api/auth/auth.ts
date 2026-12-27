import { UnauthorizedError, request } from "../client/client"

export type Me = { user: string; name: string | null; owner: boolean }
export type Invite = { user_id: string; link: string }

type Challenge<Options> = { challenge_id: string; options: Options }

export async function getMe(): Promise<Me | null> {
  try {
    return await request<Me>("/auth/me")
  } catch (error) {
    if (error instanceof UnauthorizedError) return null
    throw error
  }
}

export function signOut(): Promise<void> {
  return request("/auth/sign-out", { method: "POST" })
}

// The old key stops working as soon as the server makes this one.
export async function makeShortcutKey(): Promise<string> {
  const { key } = await request<{ key: string }>("/auth/shortcut-key", {
    method: "POST",
  })
  return key
}

export function saveName(name: string): Promise<Me> {
  return request<Me>("/auth/me/name", {
    method: "PUT",
    body: JSON.stringify({ name }),
  })
}

export function makeInvite(userId: string, newPhone = false): Promise<Invite> {
  return request<Invite>("/auth/invites", {
    method: "POST",
    body: JSON.stringify({ user_id: userId, new_phone: newPhone }),
  })
}

export function deleteAccount(): Promise<void> {
  return request("/auth/me", { method: "DELETE" })
}

export function passkeysSupported(): boolean {
  return (
    typeof PublicKeyCredential !== "undefined" &&
    "parseCreationOptionsFromJSON" in PublicKeyCredential
  )
}

// Make a passkey from an invite link, then the server signs us in.
export async function acceptInvite(invite: string): Promise<Me> {
  const { challenge_id, options } = await request<
    Challenge<PublicKeyCredentialCreationOptionsJSON>
  >("/auth/register/options", {
    method: "POST",
    body: JSON.stringify({ invite }),
  })
  // The phone asks for Face ID and makes the new key pair.
  const credential = await navigator.credentials.create({
    publicKey: PublicKeyCredential.parseCreationOptionsFromJSON(options),
  })
  return request<Me>("/auth/register", {
    method: "POST",
    body: JSON.stringify({
      invite,
      challenge_id,
      credential: asJSON(credential),
    }),
  })
}

export async function signInWithPasskey(): Promise<Me> {
  const { challenge_id, options } = await request<
    Challenge<PublicKeyCredentialRequestOptionsJSON>
  >("/auth/sign-in/options", { method: "POST" })
  const credential = await navigator.credentials.get({
    publicKey: PublicKeyCredential.parseRequestOptionsFromJSON(options),
  })
  return request<Me>("/auth/sign-in", {
    method: "POST",
    body: JSON.stringify({ challenge_id, credential: asJSON(credential) }),
  })
}

function asJSON(credential: Credential | null) {
  if (!(credential instanceof PublicKeyCredential)) {
    throw new Error("No passkey came back. Try again.")
  }
  return credential.toJSON()
}

export function passkeyErrorMessage(error: unknown): string {
  if (error instanceof DOMException) {
    if (error.name === "NotAllowedError")
      return "The passkey was cancelled or timed out. Try again."
    if (error.name === "InvalidStateError")
      return "This device already has your passkey. Sign in with it instead."
  }

  if (error instanceof TypeError)
    return "Couldn't reach the server. Check your connection and try again."
  if (error instanceof Error) return error.message
  return "Something went wrong. Try again."
}
