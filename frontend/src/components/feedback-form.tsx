"use client";

import { useActionState, useState } from "react";
import { ThumbsDown, ThumbsUp, Loader2 } from "lucide-react";
import { sendFeedback, type FeedbackState } from "@/app/actions";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";

export function FeedbackForm({ clientId, dealId, current }: { clientId: string; dealId: string; current: "up" | "down" | null }) {
  const [state, action, pending] = useActionState<FeedbackState, FormData>(sendFeedback, null);
  const [reaction, setReaction] = useState<"up" | "down" | null>(null);

  return (
    <form action={action} className="space-y-2">
      <input type="hidden" name="client_id" value={clientId} />
      <input type="hidden" name="deal_id" value={dealId} />
      <input type="hidden" name="reaction" value={reaction ?? ""} />
      <div className="flex items-center gap-2">
        <Button type="button" size="sm" variant={reaction === "up" ? "default" : "outline"} onClick={() => setReaction("up")} aria-label="Thumbs up">
          <ThumbsUp /> Up
        </Button>
        <Button type="button" size="sm" variant={reaction === "down" ? "destructive" : "outline"} onClick={() => setReaction("down")} aria-label="Thumbs down">
          <ThumbsDown /> Down
        </Button>
        {current && <span className="text-xs text-muted-foreground">Client&apos;s last reaction: {current === "up" ? "👍" : "👎"}</span>}
      </div>
      {reaction && (
        <div className="space-y-2">
          <Textarea name="comment" placeholder="Optional comment, in the client's words (e.g. 'Too close to the neighbors')" rows={2} />
          <Button type="submit" size="sm" disabled={pending}>
            {pending && <Loader2 className="animate-spin" />} Save feedback
          </Button>
        </div>
      )}
      {state && <p className={state.ok ? "text-xs text-emerald-700" : "text-xs text-destructive"}>{state.message}</p>}
    </form>
  );
}
