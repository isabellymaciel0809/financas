import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ChevronLeft, ChevronRight, Sparkles, TrendingUp, Upload } from "lucide-react";
import { useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { Notify, OnQueued, Page } from "../App";
import { api, type CategorizationStats, type ProductionAccuracy, type SpendingAlert } from "../api";
import { Button, Card } from "../components/ui";
import { formatDate, formatMoney, formatMonthLong, formatMonthShort, shiftMonth } from "../format";

// Paletas validadas para daltonismo (scripts/validate_palette.js do skill dataviz).
const COLORS = { income: "#2a78d6", expense: "#eb6834", grid: "#e1e0d9", axis: "#898781" };
const SOURCE_COLORS: Record<keyof CategorizationStats, string> = {
  rule: "#2a78d6",
  llm: "#1baf7a",
  memory: "#6250d6",
  none: "#d6d3cc",
};
const SOURCE_LABELS: Record<keyof CategorizationStats, string> = {
  rule: "Regras",
  llm: "IA",
  memory: "Memória",
  none: "Pendentes",
};
const TOP_CATEGORIES = 7;

export default function Dashboard({ onNavigate, notify, onQueued }: {
  onNavigate: (p: Page) => void;
  notify: Notify;
  onQueued: OnQueued;
}) {
  const [month, setMonth] = useState<string | undefined>();
  const queryClient = useQueryClient();
  const summary = useQuery({ queryKey: ["summary", month], queryFn: () => api.summary(month) });

  const demo = useMutation({
    mutationFn: api.loadDemo,
    onSuccess: (result) => {
      queryClient.invalidateQueries();
      onQueued(result.llm_queued);
      notify(
        `${result.imported} transações de exemplo importadas.` +
          (result.llm_queued ? ` A IA está categorizando ${result.llm_queued} em segundo plano.` : ""),
      );
    },
    onError: (error) => notify(error.message, "error"),
  });

  if (summary.isPending) return <p className="text-slate-500">Carregando...</p>;
  if (summary.isError)
    return <p className="text-red-600">Não foi possível falar com a API: {summary.error.message}</p>;

  const data = summary.data;
  const current = data.month;

  if (data.transaction_count === 0 && data.monthly.every((m) => !m.income_cents && !m.expense_cents)) {
    return (
      <Card className="mx-auto max-w-xl text-center">
        <div className="py-8">
          <div className="mx-auto mb-4 grid size-14 place-items-center rounded-2xl bg-emerald-50 text-emerald-600">
            <Sparkles />
          </div>
          <h1 className="text-xl font-semibold text-slate-900">Comece importando um extrato</h1>
          <p className="mt-2 text-slate-500">
            Envie o CSV ou OFX do seu banco e a categorização acontece automaticamente: memória
            das suas correções, regras e, por último, um modelo de linguagem local.
          </p>
          <div className="mt-6 flex justify-center gap-3">
            <Button onClick={() => onNavigate("import")}>
              <Upload size={16} /> Importar extrato
            </Button>
            <Button variant="ghost" onClick={() => demo.mutate()} disabled={demo.isPending}>
              {demo.isPending ? "Carregando..." : "Usar dados de exemplo"}
            </Button>
          </div>
        </div>
      </Card>
    );
  }

  const stats = data.categorized_by;
  const totalSources = stats.memory + stats.rule + stats.llm + stats.none;
  const automated = totalSources ? Math.round(((totalSources - stats.none) / totalSources) * 100) : 0;

  const categories = data.expenses_by_category;
  const top = categories.slice(0, TOP_CATEGORIES);
  const rest = categories.slice(TOP_CATEGORIES).reduce((sum, c) => sum + c.total_cents, 0);
  const ranked = rest ? [...top, { category_id: -1, name: "Outras", icon: "…", color: "", total_cents: rest }] : top;
  const maxCategory = Math.max(1, ...ranked.map((c) => c.total_cents));

  const monthly = data.monthly.map((m) => ({
    label: formatMonthShort(m.month),
    Receitas: m.income_cents / 100,
    Despesas: m.expense_cents / 100,
  }));

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between gap-4">
        <h1 className="text-2xl font-semibold text-slate-900">{formatMonthLong(current)}</h1>
        <div className="flex gap-1">
          <Button variant="ghost" aria-label="Mês anterior" onClick={() => setMonth(shiftMonth(current, -1))}>
            <ChevronLeft size={16} />
          </Button>
          <Button variant="ghost" aria-label="Próximo mês" onClick={() => setMonth(shiftMonth(current, 1))}>
            <ChevronRight size={16} />
          </Button>
        </div>
      </div>

      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <StatTile label="Receitas" value={formatMoney(data.income_cents)} />
        <StatTile label="Despesas" value={formatMoney(data.expense_cents)} />
        <StatTile
          label="Saldo do mês"
          value={formatMoney(data.balance_cents)}
          tone={data.balance_cents >= 0 ? "good" : "bad"}
        />
        <StatTile
          label="Categorizado automaticamente"
          value={`${automated}%`}
          hint={`${data.transaction_count} transações no mês`}
        />
      </div>

      {data.alerts.length > 0 && <Alerts alerts={data.alerts} />}

      <div className="grid gap-6 lg:grid-cols-5">
        <Card title="Despesas por categoria" className="lg:col-span-2">
          {ranked.length === 0 ? (
            <p className="text-sm text-slate-500">Nenhuma despesa neste mês.</p>
          ) : (
            <ul className="space-y-3">
              {ranked.map((c) => (
                <li key={c.category_id ?? "none"} title={`${c.name}: ${formatMoney(c.total_cents)}`}>
                  <div className="mb-1 flex justify-between text-sm">
                    <span className="text-slate-700">
                      {c.icon} {c.name}
                    </span>
                    <span className="font-medium tabular-nums text-slate-900">{formatMoney(c.total_cents)}</span>
                  </div>
                  <div className="h-2 rounded-full bg-slate-100">
                    <div
                      className="h-2 rounded-full"
                      style={{ width: `${(c.total_cents / maxCategory) * 100}%`, background: COLORS.income }}
                    />
                  </div>
                </li>
              ))}
            </ul>
          )}
        </Card>

        <Card title="Receitas e despesas por mês" className="lg:col-span-3">
          <div className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={monthly} barGap={2} margin={{ left: 8, right: 8 }}>
                <CartesianGrid vertical={false} stroke={COLORS.grid} />
                <XAxis dataKey="label" tickLine={false} axisLine={{ stroke: "#c3c2b7" }} tick={{ fill: COLORS.axis, fontSize: 12 }} />
                <YAxis
                  tickLine={false}
                  axisLine={false}
                  width={64}
                  tick={{ fill: COLORS.axis, fontSize: 12 }}
                  tickFormatter={(v: number) => `R$ ${(v / 1000).toLocaleString("pt-BR", { maximumFractionDigits: 1 })}k`}
                />
                <Tooltip
                  cursor={{ fill: "rgba(11,11,11,0.04)" }}
                  formatter={(value) => formatMoney(Math.round(Number(value) * 100))}
                  contentStyle={{ borderRadius: 12, border: "1px solid #e2e8f0", fontSize: 13 }}
                />
                <Legend iconType="circle" wrapperStyle={{ fontSize: 13 }} />
                <Bar dataKey="Receitas" fill={COLORS.income} radius={[4, 4, 0, 0]} maxBarSize={28} />
                <Bar dataKey="Despesas" fill={COLORS.expense} radius={[4, 4, 0, 0]} maxBarSize={28} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Card>
      </div>

      <div className="grid gap-6 lg:grid-cols-5">
        <Card
          title="Como suas transações deste mês foram categorizadas"
          className="lg:col-span-3"
          action={
            stats.none > 0 && (
              <Button variant="ghost" onClick={() => onNavigate("transactions")}>
                Revisar {stats.none} pendentes
              </Button>
            )
          }
        >
          <SourceBar stats={stats} />
          <p className="mt-3 text-sm text-slate-500">
            Etapas baratas e determinísticas vêm primeiro; o modelo de linguagem só recebe o que
            sobrou. Cada correção sua vira memória e vale para as próximas importações.
          </p>
        </Card>

        <AccuracyCard className="lg:col-span-2" />
      </div>
    </div>
  );
}

const ACCURACY_ROWS: {
  key: Exclude<keyof ProductionAccuracy, "since" | "total">;
  label: string;
  sub?: boolean;
}[] = [
  { key: "rule", label: "Regras" },
  { key: "llm", label: "IA" },
  { key: "llm_low_confidence", label: "confiança abaixo de 60%", sub: true },
  { key: "memory", label: "Memória" },
];

const percent = (value: number | null) => (value === null ? "—" : `${Math.round(value * 100)}%`);

/** Acerto no uso real: quanto do que foi sugerido você não precisou corrigir (todos os meses). */
function AccuracyCard({ className }: { className?: string }) {
  const query = useQuery({ queryKey: ["accuracy"], queryFn: api.accuracy });
  if (!query.data) return null;
  const { total, since } = query.data;

  return (
    <Card title="Acerto da categorização" className={className}>
      {total.suggested === 0 ? (
        <p className="text-sm text-slate-500">
          A medição começa na próxima importação: cada sugestão automática fica guardada, e cada
          correção sua conta como erro.
        </p>
      ) : (
        <>
          <p className="text-2xl font-semibold text-slate-900">{percent(total.accuracy)}</p>
          <p className="text-sm text-slate-500">
            {total.corrected} de {total.suggested} sugestões corrigidas por você
            {since && ` desde ${formatDate(since)}`}
          </p>
          <table className="mt-4 w-full text-sm">
            <thead>
              <tr className="text-left text-slate-500">
                <th className="pb-1 font-normal">Etapa</th>
                <th className="pb-1 text-right font-normal">Sugeridas</th>
                <th className="pb-1 text-right font-normal">Corrigidas</th>
                <th className="pb-1 text-right font-normal">Acerto</th>
              </tr>
            </thead>
            <tbody className="tabular-nums text-slate-700">
              {ACCURACY_ROWS.map(({ key, label, sub }) => {
                const row = query.data[key];
                return (
                  <tr key={key} className={sub ? "text-slate-500" : "border-t border-slate-100"}>
                    <td className={sub ? "py-1.5 pl-4" : "py-1.5"}>{sub ? `↳ ${label}` : label}</td>
                    <td className="py-1.5 text-right">{row.suggested}</td>
                    <td className="py-1.5 text-right">{row.corrected}</td>
                    <td className="py-1.5 text-right font-medium text-slate-900">{percent(row.accuracy)}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
          <p className="mt-3 text-xs text-slate-400">
            O que você não corrigiu conta como certo, então é um teto. A linha da IA com confiança
            abaixo de 60% é a mais fiel: essas sugestões aparecem no filtro "Só o que precisa de
            revisão".
          </p>
        </>
      )}
    </Card>
  );
}

/** Categorias em que o mês passou muito da média dos meses anteriores. */
function Alerts({ alerts }: { alerts: SpendingAlert[] }) {
  return (
    <section
      aria-label="Gastos fora do padrão"
      className="rounded-2xl border border-amber-200 bg-amber-50 p-4"
    >
      <h2 className="flex items-center gap-2 text-sm font-semibold text-amber-900">
        <TrendingUp size={16} /> Fora do padrão neste mês
      </h2>
      <ul className="mt-2 space-y-1.5 text-sm text-amber-950">
        {alerts.map((a) => {
          const months = a.baseline_months === 1 ? "no mês anterior" : `nos ${a.baseline_months} meses anteriores`;
          return (
            <li key={a.category_id}>
              {a.icon} <strong>{a.name}</strong>: {formatMoney(a.current_cents)}
              {a.baseline_cents > 0 ? (
                <>
                  , <strong>{Math.round((a.current_cents / a.baseline_cents - 1) * 100)}% acima</strong> da média{" "}
                  {months} ({formatMoney(a.baseline_cents)})
                </>
              ) : (
                <>, sem nenhum gasto nessa categoria {months}</>
              )}
            </li>
          );
        })}
      </ul>
    </section>
  );
}

function StatTile({ label, value, hint, tone }: { label: string; value: string; hint?: string; tone?: "good" | "bad" }) {
  return (
    <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm">
      <p className="text-sm text-slate-500">{label}</p>
      <p
        className={`mt-1 text-2xl font-semibold ${
          tone === "good" ? "text-emerald-700" : tone === "bad" ? "text-red-600" : "text-slate-900"
        }`}
      >
        {value}
      </p>
      {hint && <p className="mt-1 text-xs text-slate-400">{hint}</p>}
    </div>
  );
}

function SourceBar({ stats }: { stats: CategorizationStats }) {
  const order: (keyof CategorizationStats)[] = ["rule", "llm", "memory", "none"];
  const total = order.reduce((sum, key) => sum + stats[key], 0);
  if (!total) return <p className="text-sm text-slate-500">Nenhuma transação neste mês.</p>;
  return (
    <div>
      <div className="flex h-4 gap-0.5 overflow-hidden rounded-full">
        {order
          .filter((key) => stats[key] > 0)
          .map((key) => (
            <div
              key={key}
              title={`${SOURCE_LABELS[key]}: ${stats[key]}`}
              style={{ width: `${(stats[key] / total) * 100}%`, background: SOURCE_COLORS[key] }}
            />
          ))}
      </div>
      <ul className="mt-3 flex flex-wrap gap-x-5 gap-y-1 text-sm text-slate-600">
        {order.map((key) => (
          <li key={key} className="flex items-center gap-2">
            <span className="size-2.5 rounded-full" style={{ background: SOURCE_COLORS[key] }} />
            {SOURCE_LABELS[key]} <strong className="tabular-nums text-slate-900">{stats[key]}</strong>
            <span className="text-slate-400">({Math.round((stats[key] / total) * 100)}%)</span>
          </li>
        ))}
      </ul>
    </div>
  );
}
