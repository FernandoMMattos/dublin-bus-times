import { nullIfNotFound, request } from "./client/client"

export type Service = { route: string; towards: string }

export type Stop = {
  id: string
  code: string
  name: string
  serves: Service[]
}

export type StopsById = Record<string, Stop | null>

export function searchStops(query: string): Promise<Stop[]> {
  const params = new URLSearchParams({ q: query })
  return request<Stop[]>(`/stops?${params}`)
}

export function getStop(id: string): Promise<Stop | null> {
  return nullIfNotFound(request<Stop>(`/stops/${encodeURIComponent(id)}`))
}

export async function getStops(ids: string[]): Promise<StopsById> {
  const stops = await Promise.all(ids.map(getStop))
  return Object.fromEntries(ids.map((id, index) => [id, stops[index]]))
}
