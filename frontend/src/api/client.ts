import { loadToken } from "../lib/token"

export class UnauthorizedError extends Error {}

export async function request<T>(
  path: string,
  options: RequestInit = {},
): Promise<T> {
  const response = await fetch(path, {
    ...options,
    headers: {
      Authorization: `Bearer ${loadToken()}`,
      "Content-Type": "application/json",
    },
  })
  if (response.status === 401) throw new UnauthorizedError()
  if (!response.ok) throw new Error(`server error ${response.status}`)
  return response.json()
}
