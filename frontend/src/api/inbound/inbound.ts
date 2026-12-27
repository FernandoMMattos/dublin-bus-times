import { request } from "../client/client"

// What has come to my schedule address. The address itself isn't here: the
// server only keeps a hash of its key, so it's shown once, when it's made.
export type AddressStatus = {
  has_address: boolean
  gmail_code: string | null
  last_email_at: string | null
  days_changed: number | null
}

export function getAddressStatus(): Promise<AddressStatus> {
  return request<AddressStatus>("/inbound/address")
}

// The old address stops working as soon as the server makes this one.
export async function makeAddress(): Promise<string> {
  const { address } = await request<{ address: string }>("/inbound/address", {
    method: "POST",
  })
  return address
}
