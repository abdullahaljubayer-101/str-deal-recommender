import { BedDouble, MapPin } from "lucide-react";
import type { Recommendation } from "@/lib/api";
import { money, pct, SETTING } from "@/lib/format";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader } from "@/components/ui/card";
import { FeedbackForm } from "@/components/feedback-form";

function Coc({ label, value }: { label: string; value: number }) {
  const tone = value >= 0.08 ? "text-emerald-700" : value >= 0.03 ? "text-foreground" : "text-destructive";
  return (
    <div className="rounded-md bg-muted px-3 py-2 text-center">
      <div className="text-[11px] uppercase tracking-wide text-muted-foreground">CoC {label}</div>
      <div className={`text-base font-semibold tabular-nums ${tone}`}>{pct(value)}</div>
    </div>
  );
}

export function DealCard({ r, clientId }: { r: Recommendation; clientId: string }) {
  const pros = r.reasons.filter((x) => x.points > 0);
  const cons = r.reasons.filter((x) => x.points < 0);
  return (
    <Card className="gap-3">
      <CardHeader className="grid-cols-[auto_1fr_auto] items-center gap-3">
        <div className="flex size-9 items-center justify-center rounded-full bg-primary text-sm font-bold text-primary-foreground">#{r.rank}</div>
        <div>
          <div className="font-semibold">
            {r.deal_id} · {r.city}, {r.state}
          </div>
          <div className="flex flex-wrap items-center gap-x-3 text-sm text-muted-foreground">
            <span className="inline-flex items-center gap-1"><MapPin className="size-3.5" />{r.market ?? "Unknown market"}</span>
            {r.setting && <span>{SETTING[r.setting]}</span>}
            <span className="inline-flex items-center gap-1"><BedDouble className="size-3.5" />{r.bedrooms ?? "?"} bd · {r.baths ?? "?"} ba</span>
            <span>{money(r.price)}</span>
          </div>
        </div>
        <div className="text-right">
          <div className="text-2xl font-bold tabular-nums">{r.score}</div>
          <div className="text-[11px] text-muted-foreground">fit score</div>
        </div>
      </CardHeader>
      <CardContent className="space-y-3">
        <div className="grid grid-cols-4 gap-2">
          <div className="rounded-md border px-3 py-2 text-center">
            <div className="text-[11px] uppercase tracking-wide text-muted-foreground">Cash needed</div>
            <div className="text-base font-semibold tabular-nums">{money(r.numbers.cash_needed)}</div>
          </div>
          <Coc label="low" value={r.numbers.coc.low} />
          <Coc label="mid" value={r.numbers.coc.mid} />
          <Coc label="high" value={r.numbers.coc.high} />
        </div>
        <p className="text-sm leading-relaxed">{r.explanation}</p>
        <div className="flex flex-wrap gap-1.5">
          {pros.slice(0, 4).map((p) => (
            <Badge key={p.text} variant="success">+{p.points} {p.text}</Badge>
          ))}
          {cons.slice(0, 3).map((p) => (
            <Badge key={p.text} variant="warning">{p.points} {p.text}</Badge>
          ))}
        </div>
        {r.data_flags && r.data_flags.length > 0 && (
          <div className="rounded-md border border-amber-300 bg-amber-50 px-3 py-2 text-xs text-amber-900">
            <p className="font-medium">Check the data before sending</p>
            <ul className="mt-1 list-disc pl-4">
              {r.data_flags.map((f) => <li key={f}>{f}</li>)}
            </ul>
          </div>
        )}
        {(r.bedrooms_note || r.alternatives?.length || r.other_plans.length > 0) && (
          <div className="space-y-1 text-xs text-muted-foreground">
            {r.bedrooms_note && <p>Note: {r.bedrooms_note}.</p>}
            {r.other_plans.length > 0 && (
              <p>
                Same house as {r.other_plans.join(", ")} (different upgrade plan).
                {r.alternatives?.map((a) => ` ${a.deal_id}: ${money(a.cash_needed)} cash, ${pct(a.coc.mid)} CoC mid.`)}
              </p>
            )}
          </div>
        )}
        <details className="text-xs text-muted-foreground">
          <summary className="cursor-pointer select-none">Details: highlights, analyst notes, yearly cash flow</summary>
          <ul className="mt-2 list-disc pl-5">
            {r.highlights.map((h) => <li key={h}>{h}</li>)}
          </ul>
          {r.analyst_notes && <p className="mt-1">Analyst: {r.analyst_notes}</p>}
          <p className="mt-1">
            Cash flow / yr: low {money(r.numbers.cash_flow.low)}, mid {money(r.numbers.cash_flow.mid)}, high {money(r.numbers.cash_flow.high)} · debt service {money(r.numbers.debt_service)} · setup {money(r.numbers.setup_cost)}
            {r.est_year1_tax_savings ? ` · est. year-1 tax savings ${money(r.est_year1_tax_savings)}` : ""}
          </p>
        </details>
        <FeedbackForm clientId={clientId} dealId={r.deal_id} current={r.client_reaction} />
      </CardContent>
    </Card>
  );
}
