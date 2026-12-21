import { request } from "../client/client"

type Topic = { topic: string | null }

export async function getTopic(): Promise<string | null> {
  const { topic } = await request<Topic>("/ntfy/topic")
  return topic
}

export async function makeTopic(): Promise<string> {
  const { topic } = await request<{ topic: string }>("/ntfy/topic", {
    method: "POST",
  })
  return topic
}

export function sendTestAlert(): Promise<void> {
  return request("/ntfy/test", { method: "POST" })
}
