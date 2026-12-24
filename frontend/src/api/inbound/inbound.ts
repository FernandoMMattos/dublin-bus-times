import { request } from "../client/client"

export type AddressStatus = {
  has_address: boolean
  gmail_code: string | null
  last_email_at: string | null
  days_changed: number | null
}

export function getAddressStatus(): Promise<AddressStatus> {
  return request<AddressStatus>("/inbound/address")
}

export async function makeAddress(): Promise<string> {
  const { address } = await request<{ address: string }>("/inbound/address", {
    method: "POST",
  })
  return address
}
