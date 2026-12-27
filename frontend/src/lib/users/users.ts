const USER_ID = /^[a-z0-9-]{1,30}$/

export function userIdFrom(typed: string): string | null {
  const userId = typed.trim().toLowerCase()
  return USER_ID.test(userId) ? userId : null
}
