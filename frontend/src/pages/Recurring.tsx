import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, Repeat, Undo2, Upload } from "lucide-react";
import type { Notify, Page } from "../App";
import { api, type RecurringItem } from "../api";
import { Button, Card, StatTile } from "../components/ui";
import { formatDate, formatMoney } from "../format";

const monthName = (iso: string) => {
  const [year, month] = iso.split("-").map(Number);
  return new Date(year, month - 1, 1).toLocaleDateString("pt-BR", { month: "long" });
};

/** Assinaturas e contas fixas que o backend achou no extrato (regra fixa, sem IA). */
export default function Recurring({ onNavigate, notify }: {
  onNavigate: (p: Page) => void;
  notify: Notify;
}) {
  const queryClient = useQueryClient();
  const query = useQuery({ queryKey: ["recurring"], queryFn: api.recurring });

  const toggle = useMutation({
    mutationFn: (item: RecurringItem) =>
      item.dismissed
        ? api.undoDismissRecurring(item.merchant_key)
        : api.dismissRecurring(item.merchant_key),
    onSuccess: (_, item) => {
      queryClient.invalidateQueries({ queryKey: ["recurring"] });
      notify(item.dismissed ? `${item.name} voltou para a lista.` : `${item.name} saiu do total mensal.`);
    },
    onError: (error) => notify(error.message, "error"),
  });

  if (query.isPending) return <p className="text-slate-500">Carregando...</p>;
  if (query.isError)
    return <p className="text-red-600">Não foi possível falar com a API: {query.error.message}</p>;

  const data = query.data;
  if (data.reference_date === null || data.items.length === 0) {
    return (
      <Card className="mx-auto max-w-xl text-center">
        <div className="py-8">
          <div className="mx-auto mb-4 grid size-14 place-items-center rounded-2xl bg-emerald-50 text-emerald-600">
            <Repeat />
          </div>
          <h1 className="text-xl font-semibold text-slate-900">Nenhuma assinatura encontrada</h1>
          <p className="mt-2 text-slate-500">
            {data.reference_date === null
              ? "Importe um extrato para ver suas assinaturas e contas fixas."
              : "Uma cobrança entra aqui depois de aparecer 3 meses seguidos (2, se o valor for igual ao centavo; 4, se o valor variar, como a conta de luz). Importe mais meses de extrato."}
          </p>
          <div className="mt-6 flex justify-center">
            <Button onClick={() => onNavigate("import")}>
              <Upload size={16} /> Importar extrato
            </Button>
          </div>
        </div>
      </Card>
    );
  }

  const reference = data.reference_date;
  const active = data.items.filter((i) => !i.dismissed);
  const dismissed = data.items.filter((i) => i.dismissed);
  const attention = active.filter((i) => i.late || i.previous_cents !== null);
  const fixedCount = active.filter((i) => i.fixed).length;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold text-slate-900">Assinaturas e contas fixas</h1>
        <p className="mt-1 text-sm text-slate-500">
          Com base no extrato até {formatDate(reference)}, a última transação importada.
        </p>
      </div>

      <div className="grid grid-cols-2 gap-4 lg:grid-cols-3">
        <StatTile
          label="Por mês"
          value={formatMoney(data.monthly_total_cents)}
          hint={`${fixedCount} de valor fixo, ${active.length - fixedCount} de valor variável`}
        />
        <StatTile
          label={`Ainda cai em ${monthName(reference)}`}
          value={formatMoney(data.upcoming_this_month_cents)}
          hint={`depois de ${formatDate(reference)}`}
        />
        <StatTile
          label="Pedem atenção"
          value={String(attention.length)}
          hint="reajustes e cobranças que não vieram"
          tone={attention.length ? "bad" : undefined}
        />
      </div>

      {attention.length > 0 && <Attention items={attention} />}

      <Card title={`${active.length} encontradas no extrato`}>
        <RecurringTable items={active} onToggle={toggle.mutate} busy={toggle.isPending} />
        <p className="mt-4 text-xs text-slate-400">
          Regra fixa, sem IA: uma cobrança por mês (25 a 35 dias entre elas) com valor parecido.
          Valor variável (luz, água) entra pela média dos últimos meses. Se algo aqui não for
          assinatura, tire do total com "Não é assinatura".
        </p>
      </Card>

      {dismissed.length > 0 && (
        <Card title="Marcadas como não assinatura">
          <RecurringTable items={dismissed} onToggle={toggle.mutate} busy={toggle.isPending} />
        </Card>
      )}
    </div>
  );
}

function Attention({ items }: { items: RecurringItem[] }) {
  return (
    <section aria-label="Pedem atenção" className="rounded-2xl border border-amber-200 bg-amber-50 p-4">
      <h2 className="flex items-center gap-2 text-sm font-semibold text-amber-900">
        <AlertTriangle size={16} /> Pedem atenção
      </h2>
      <ul className="mt-2 space-y-1.5 text-sm text-amber-950">
        {items.map((i) => (
          <li key={i.merchant_key}>
            <strong>{i.name}</strong>
            {i.previous_cents !== null && (
              <>
                : reajuste de {formatMoney(i.previous_cents)} para{" "}
                <strong>{formatMoney(i.amount_cents)}</strong> em {formatDate(i.last_date)}
              </>
            )}
            {i.previous_cents !== null && i.late && ";"}
            {i.late && (
              <>
                {i.previous_cents === null && ":"} a cobrança prevista para {formatDate(i.next_date)}{" "}
                ainda não apareceu ({i.days_late} dias). Foi cancelada ou mudou de cartão?
              </>
            )}
          </li>
        ))}
      </ul>
    </section>
  );
}

function RecurringTable({ items, onToggle, busy }: {
  items: RecurringItem[];
  onToggle: (item: RecurringItem) => void;
  busy: boolean;
}) {
  return (
    <div className="overflow-x-auto">
      {/* Larguras fixas: a tabela das descartadas fica alinhada com a de cima. */}
      <table className="w-full min-w-[720px] table-fixed text-sm">
        <thead>
          <tr className="text-left text-slate-500">
            <th className="pb-2 font-normal">Estabelecimento</th>
            <th className="w-32 pb-2 font-normal">Tipo</th>
            <th className="w-28 pb-2 text-right font-normal">Por mês</th>
            <th className="w-28 pb-2 pl-4 font-normal">Última</th>
            <th className="w-40 pb-2 font-normal">Próxima</th>
            <th className="w-40 pb-2" />
          </tr>
        </thead>
        <tbody className="text-slate-700">
          {items.map((i) => (
            <tr key={i.merchant_key} className={`border-t border-slate-100 ${i.dismissed ? "text-slate-400" : ""}`}>
              <td className="truncate py-2.5 pr-4">
                <p className={`truncate font-medium ${i.dismissed ? "" : "text-slate-900"}`} title={i.description}>
                  {i.name}
                </p>
                <p className="text-xs text-slate-500">
                  {i.category ? `${i.category.icon} ${i.category.name}` : "Sem categoria"} ·{" "}
                  {i.charges} cobranças seguidas
                </p>
              </td>
              <td className="py-2.5 pr-4">
                <span
                  className={`rounded-full px-2 py-0.5 text-xs font-medium ring-1 ring-inset ${
                    i.fixed && !i.dismissed
                      ? "bg-sky-50 text-sky-700 ring-sky-200"
                      : "bg-slate-100 text-slate-500 ring-slate-200"
                  }`}
                  title={i.fixed ? "Mesmo valor todo mês" : "O valor muda: entra a média dos últimos meses"}
                >
                  {i.fixed ? "Valor fixo" : "Valor variável"}
                </span>
              </td>
              <td className="py-2.5 text-right font-medium tabular-nums">
                {!i.fixed && "~"}
                {formatMoney(i.amount_cents)}
              </td>
              <td className="py-2.5 pl-4 tabular-nums">{formatDate(i.last_date)}</td>
              <td className={`py-2.5 tabular-nums ${i.late && !i.dismissed ? "font-medium text-amber-700" : ""}`}>
                {formatDate(i.next_date)}
                {i.late && !i.dismissed && " (atrasada)"}
              </td>
              <td className="py-2.5 text-right">
                <Button variant="ghost" className="px-3 py-1 text-xs" disabled={busy} onClick={() => onToggle(i)}>
                  {i.dismissed ? (
                    <>
                      <Undo2 size={12} /> Desfazer
                    </>
                  ) : (
                    "Não é assinatura"
                  )}
                </Button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
