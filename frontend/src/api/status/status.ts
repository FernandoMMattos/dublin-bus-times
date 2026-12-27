import { request } from "../client/client"

export type Outage = {
  started: string
  ended: string
}

type Status = {
  outage: Outage | null
}

export async function getOutage(): Promise<Outage | null> {
  const status = await request<Status>("/status")
  return status.outage
}
