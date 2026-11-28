"use server";

import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";
import { API_URL } from "@/lib/api";

export type FeedbackState = { ok: boolean; message: string } | null;

export async function sendFeedback(_prev: FeedbackState, form: FormData): Promise<FeedbackState> {
  const client_id = String(form.get("client_id"));
  const deal_id = String(form.get("deal_id"));
  const reaction = String(form.get("reaction"));
  const comment = String(form.get("comment") ?? "").trim();
  const res = await fetch(`${API_URL}/feedback`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ client_id, deal_id, reaction, comment: comment || null }),
  });
  if (!res.ok) {
    return { ok: false, message: `Could not save feedback (${res.status}).` };
  }
  revalidatePath(`/clients/${client_id}`);
  // The card may move to "Filtered out", so confirm at page level instead of inside the card.
  redirect(`/clients/${client_id}?saved=${deal_id}&reaction=${reaction}`);
}
