import Link from "next/link";
import { notFound } from "next/navigation";
import { AlertTriangle, CheckCircle2, Compass, Lightbulb, MessageSquareQuote, Phone, ThumbsDown, ThumbsUp } from "lucide-react";
import { api, type RecommendationsResponse } from "@/lib/api";
import { FOCUS, money, pct, RULE, SETTING } from "@/lib/format";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { DealCard } from "@/components/deal-card";
import { cn } from "@/lib/utils";

export const dynamic = "force-dynamic";

const TOP_N = 5;
const SHOWN_SIGNALS = new Set(["unsure", "question", "timing_pass"]);

export default async function ClientPage({
  params,
  searchParams,
}: {
  params: Promise<{ id: string }>;
  searchParams: Promise<{ saved?: string; reaction?: string }>;
}) {
  const { id } = await params;
  const { saved, reaction } = await searchParams;
  const [clients, detail, rec] = await Promise.all([
    api.clients(),
    api.client(id).catch(() => null),
    api.recommendations(id).catch(() => null),
  ]);
  if (!detail || !rec) notFound();
  const p = detail.profile as Record<string, any>;
  const signals = rec.signals.filter((s) => !SHOWN_SIGNALS.has(s.kind));
  const byKind = new Map<string, typeof signals>();
  signals.forEach((s) => byKind.set(s.label, [...(byKind.get(s.label) ?? []), s]));

  return (
    <div className="flex min-h-screen">
      {/* Client list */}
      <aside className="sticky top-0 h-screen w-72 shrink-0 overflow-y-auto border-r bg-card">
        <div className="border-b px-4 py-4">
          <div className="text-sm font-semibold">STR Search</div>
          <div className="text-xs text-muted-foreground">Deal recommender for reps</div>
        </div>
        <nav className="p-2">
          {clients.map((c) => (
            <Link
              key={c.id}
              href={`/clients/${c.id}`}
              className={cn("block rounded-md px-3 py-2 text-sm hover:bg-accent", c.id === id && "bg-accent")}
            >
              <div className="flex items-center justify-between gap-2">
                <span className="font-medium">{c.name}</span>
                {c.needs_attention && <span className="size-2 rounded-full bg-amber-500" title="Needs attention" />}
              </div>
              <div className="text-xs text-muted-foreground">
                {c.id} · {FOCUS[c.main_focus]} · {c.recommended_count} fit
              </div>
            </Link>
          ))}
        </nav>
      </aside>

      <main className="mx-auto w-full max-w-6xl space-y-5 p-6">
        {/* Client summary */}
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <h1 className="text-2xl font-semibold">{p.name} <span className="text-base font-normal text-muted-foreground">{p.id}</span></h1>
            <p className="mt-1 max-w-3xl text-sm text-muted-foreground">{detail.summary}</p>
            {p.notes && <p className="mt-1 text-sm italic text-muted-foreground">Rep notes: &ldquo;{p.notes}&rdquo;</p>}
          </div>
          <div className="flex gap-2">
            <Stat label="Recommended" value={rec.counts.recommended} />
            <Stat label="Filtered out" value={rec.counts.excluded} />
            <Stat label="Cash limit" value={money(rec.limits.cash_limit)} />
          </div>
        </div>

        <div className="flex flex-wrap gap-1.5">
          <Badge>{FOCUS[rec.focus]}</Badge>
          <Badge variant="secondary">{p.budget_flexibility} budget</Badge>
          <Badge variant="secondary">{Math.round(p.down_payment_pct * 100)}% down</Badge>
          <Badge variant="secondary">{p.cohost_fee_pct ? `${Math.round(p.cohost_fee_pct * 100)}% co-host` : "self-managed"}</Badge>
          <Badge variant="secondary">{p.min_bedrooms}+ bedrooms</Badge>
          <Badge variant="secondary">{p.renovation_appetite} renovation</Badge>
          {Object.entries(p.setting_rank ?? {}).sort((a: any, b: any) => a[1] - b[1]).map(([k, v]) => (
            <Badge key={k} variant="outline">#{String(v)} {SETTING[k]}</Badge>
          ))}
          {(p.wow_factors ?? []).map((w: string) => <Badge key={w} variant="outline">wow: {w}</Badge>)}
        </div>

        {saved && (
          <div className="flex items-center gap-2 rounded-lg border border-emerald-300 bg-emerald-50 px-4 py-2 text-sm text-emerald-900">
            <CheckCircle2 className="size-4" />
            Saved {reaction === "up" ? "thumbs up" : "thumbs down"} on {saved}. Recommendations recalculated
            {(() => {
              const pos = rec.recommendations.findIndex((r) => r.deal_id === saved);
              if (pos >= 0) return `: ${saved} is now #${pos + 1}.`;
              return rec.excluded.some((e) => e.deal_id === saved) ? `: ${saved} moved to Filtered out.` : ".";
            })()}
          </div>
        )}

        {/* Things the rep should know */}
        {(rec.notes.length > 0 || rec.action_items.length > 0) && (
          <Card className="border-amber-300 bg-amber-50/60 py-4">
            <CardContent className="space-y-1.5 text-sm">
              {rec.notes.map((n) => (
                <p key={n} className="flex gap-2"><AlertTriangle className="mt-0.5 size-4 shrink-0 text-amber-600" />{n}</p>
              ))}
              {rec.action_items.map((n) => (
                <p key={n} className="flex gap-2"><Lightbulb className="mt-0.5 size-4 shrink-0 text-amber-600" />{n}</p>
              ))}
            </CardContent>
          </Card>
        )}

        <Tabs defaultValue="deals">
          <TabsList>
            <TabsTrigger value="deals">Top picks ({Math.min(TOP_N, rec.counts.recommended)} of {rec.counts.recommended})</TabsTrigger>
            <TabsTrigger value="excluded">Filtered out ({rec.counts.excluded})</TabsTrigger>
            <TabsTrigger value="learned">What we learned ({signals.length})</TabsTrigger>
            <TabsTrigger value="markets">Where to buy</TabsTrigger>
            <TabsTrigger value="history">History</TabsTrigger>
          </TabsList>

          <TabsContent value="deals" className="space-y-4">
            {rec.recommendations.length === 0 && <p className="text-sm text-muted-foreground">No deal passes this client&apos;s hard rules right now.</p>}
            {rec.recommendations.slice(0, TOP_N).map((r) => <DealCard key={r.deal_id} r={r} clientId={id} />)}
            {rec.recommendations.length > TOP_N && (
              <details className="rounded-lg border bg-card p-4">
                <summary className="cursor-pointer text-sm font-medium">
                  {rec.recommendations.length - TOP_N} more deals also pass the hard rules (lower fit). Show them
                </summary>
                <div className="mt-4 space-y-4">
                  {rec.recommendations.slice(TOP_N).map((r) => <DealCard key={r.deal_id} r={r} clientId={id} />)}
                </div>
              </details>
            )}
          </TabsContent>

          <TabsContent value="excluded">
            <Card className="py-0">
              <table className="w-full text-sm">
                <thead className="border-b bg-muted/50 text-left text-xs text-muted-foreground">
                  <tr><th className="px-4 py-2">Deal</th><th className="px-4 py-2">Where</th><th className="px-4 py-2">Cash needed</th><th className="px-4 py-2">CoC low</th><th className="px-4 py-2">Why it was filtered out</th></tr>
                </thead>
                <tbody>
                  {rec.excluded.map((e) => (
                    <tr key={e.deal_id} className="border-b last:border-0 align-top">
                      <td className="px-4 py-2 font-medium">{e.deal_id}</td>
                      <td className="px-4 py-2">{e.city}, {e.state}<div className="text-xs text-muted-foreground">{e.market ?? "-"}</div></td>
                      <td className="px-4 py-2 tabular-nums">{money(e.numbers.cash_needed)}</td>
                      <td className="px-4 py-2 tabular-nums">{pct(e.numbers.coc.low)}</td>
                      <td className="space-y-1 px-4 py-2">
                        {e.rules.map((b) => (
                          <div key={b.rule}><Badge variant="destructive">{RULE[b.rule] ?? b.rule}</Badge> <span className="text-muted-foreground">{b.detail}</span></div>
                        ))}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </Card>
          </TabsContent>

          <TabsContent value="learned">
            <Card>
              <CardHeader>
                <CardTitle className="flex items-center gap-2"><MessageSquareQuote className="size-4" /> From calls and comments</CardTitle>
                <CardDescription>Each line changes the ranking. The quote shows where it came from.</CardDescription>
                <LlmStatus llm={rec.llm} />
              </CardHeader>
              <CardContent className="space-y-3">
                {[...byKind.entries()].map(([label, items]) => (
                  <div key={label}>
                    <div className="text-sm font-medium">{label}{items[0].strength >= 2 ? " (strong)" : ""}</div>
                    {items.map((s, i) => (
                      <p key={i} className="text-xs text-muted-foreground">&ldquo;{s.quote}&rdquo; <span className="opacity-70">({s.source}, {s.extractor})</span></p>
                    ))}
                  </div>
                ))}
                {signals.length === 0 && <p className="text-sm text-muted-foreground">Nothing beyond the onboarding form yet.</p>}
              </CardContent>
            </Card>
          </TabsContent>

          <TabsContent value="markets" className="grid gap-4 md:grid-cols-3">
            {rec.market_suggestions.map((m, i) => (
              <Card key={m.market_id}>
                <CardHeader>
                  <CardTitle className="flex items-center gap-2"><Compass className="size-4" /> {i + 1}. {m.market}, {m.state}</CardTitle>
                  <CardDescription>{SETTING[m.setting]} · {m.typical_traveler}</CardDescription>
                </CardHeader>
                <CardContent className="space-y-1 text-sm">
                  {m.reasons.map((r) => <p key={r}>• {r[0].toUpperCase() + r.slice(1)}</p>)}
                  {m.fitting_deals.length > 0 && <p className="pt-1 text-xs text-muted-foreground">Deals: {m.fitting_deals.join(", ")}</p>}
                </CardContent>
              </Card>
            ))}
          </TabsContent>

          <TabsContent value="history" className="grid gap-4 md:grid-cols-2">
            <Card>
              <CardHeader><CardTitle className="flex items-center gap-2"><Phone className="size-4" /> Calls</CardTitle></CardHeader>
              <CardContent className="space-y-3 text-sm">
                {detail.call_summaries.map((c) => (
                  <div key={c.call_date}><div className="text-xs text-muted-foreground">{c.call_date}</div>{c.summary}</div>
                ))}
                {detail.call_summaries.length === 0 && <p className="text-muted-foreground">No calls yet.</p>}
              </CardContent>
            </Card>
            <Card>
              <CardHeader><CardTitle>Feedback</CardTitle></CardHeader>
              <CardContent className="space-y-2 text-sm">
                {detail.feedback.map((f, i) => (
                  <div key={i} className="flex gap-2">
                    {f.reaction === "up" ? <ThumbsUp className="size-4 shrink-0 text-emerald-600" /> : <ThumbsDown className="size-4 shrink-0 text-destructive" />}
                    <div>
                      <span className="font-medium">{f.deal_id}</span> <span className="text-xs text-muted-foreground">{f.deal_city}, {f.deal_state} · {f.created_at}</span>
                      {f.comment && <div className="text-muted-foreground">&ldquo;{f.comment}&rdquo;</div>}
                    </div>
                  </div>
                ))}
                {detail.feedback.length === 0 && <p className="text-muted-foreground">No feedback yet.</p>}
              </CardContent>
            </Card>
          </TabsContent>
        </Tabs>
      </main>
    </div>
  );
}

function Stat({ label, value }: { label: string; value: string | number }) {
  return (
    <div className="rounded-lg border bg-card px-4 py-2 text-center">
      <div className="text-lg font-semibold tabular-nums">{value}</div>
      <div className="text-[11px] text-muted-foreground">{label}</div>
    </div>
  );
}

function LlmStatus({ llm }: { llm: RecommendationsResponse["llm"] }) {
  if (!llm) return null;
  const who = llm.provider ? `${llm.provider} (${llm.model})` : "";
  const text =
    llm.status === "cached" || llm.status === "live"
      ? `Read by rules + ${who}: the LLM found ${llm.llm_signals ?? 0} signals, ${llm.added_by_llm ?? 0} beyond the rules. ` +
        `${llm.input_tokens ?? 0} in / ${llm.output_tokens ?? 0} out tokens, $${(llm.cost_usd ?? 0).toFixed(5)}` +
        (llm.status === "cached" ? " (saved result, no new API call)." : " (just ran).")
      : llm.message ?? "";
  const tone = llm.status === "error" ? "text-amber-700" : "text-muted-foreground";
  return <p className={`text-xs ${tone}`}>{text}</p>;
}
