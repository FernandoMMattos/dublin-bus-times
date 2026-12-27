export class UnauthorizedError extends Error {}
export class NotFoundError extends Error {}
export class ConflictError extends Error {}

export async function request<T>(
  path: string,
  options: RequestInit = {},
): Promise<T> {
  const response = await fetch(path, {
    ...options,
    headers: {
      "Content-Type": "application/json",
    },
  })
  if (response.status === 401) throw new UnauthorizedError()
  if (response.status === 404) throw new NotFoundError()
  if (response.status === 409)
    throw new ConflictError(await errorMessage(response))
  if (!response.ok) throw new Error(await errorMessage(response))
  if (response.status === 204) return undefined as T
  return response.json()
}

export async function nullIfNotFound<T>(
  promise: Promise<T>,
): Promise<T | null> {
  try {
    return await promise
  } catch (error) {
    if (error instanceof NotFoundError) return null
    throw error
  }
}

async function errorMessage(response: Response): Promise<string> {
  try {
    const body = await response.json()
    if (typeof body.detail === "string") return body.detail
  } catch {
    // Not JSON: use the fallback below.
  }
  return `server error ${response.status}`
}
