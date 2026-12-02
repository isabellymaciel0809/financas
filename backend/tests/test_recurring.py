"""Assinaturas e contas fixas encontradas no extrato (app/services/recurring.py)."""

from datetime import date

from app.services.demo import build_demo_csv
from app.services.recurring import Charge, _next_charge, detect_series
from tests.test_isolamento import two_users  # noqa: F401 (fixture)


def _charges(*rows: tuple[str, float]) -> list[Charge]:
    """("10/08/2026", 44.90) -> Charge. Valores positivos: quanto saiu."""
    out = []
    for when, value in rows:
        day, month, year = map(int, when.split("/"))
        out.append(Charge(date(year, month, day), round(value * 100), "Compra - LOJA", None))
    return out


def _detect(*rows: tuple[str, float], reference: date | None = None):
    charges = _charges(*rows)
    return detect_series("loja", charges, reference or charges[-1].date)


# --- A regra ------------------------------------------------------------------------------------


def test_mesmo_valor_todo_mes_e_assinatura():
    r = _detect(("10/08/2026", 44.90), ("10/09/2026", 44.90), ("10/10/2026", 44.90))
    assert r is not None
    assert r.fixed and r.amount_cents == 44_90 and r.charges == 3
    assert r.next_date == date(2026, 11, 10)
    assert not r.late and r.previous_cents is None


def test_reajuste_na_ultima_cobranca():
    r = _detect(("10/08/2026", 39.90), ("10/09/2026", 39.90), ("10/10/2026", 44.90))
    assert r.fixed and r.amount_cents == 44_90
    assert r.previous_cents == 39_90
    assert r.needs_attention


def test_reajuste_avisa_uma_vez_e_continua_sendo_valor_fixo():
    # Depois do reajuste, 44,90 é o normal: não vira "conta de valor variável".
    r = _detect(
        ("10/07/2026", 39.90),
        ("10/08/2026", 39.90),
        ("10/09/2026", 44.90),
        ("10/10/2026", 44.90),
    )
    assert r.fixed and r.previous_cents is None and not r.needs_attention


def test_reajuste_grande_ainda_e_reconhecido():
    # 29,90 -> 39,90 é 33% a mais: não pode quebrar a série.
    r = _detect(("05/08/2026", 29.90), ("05/09/2026", 29.90), ("05/10/2026", 39.90))
    assert r.previous_cents == 29_90 and r.amount_cents == 39_90


def test_conta_de_valor_variavel():
    r = _detect(
        ("08/07/2026", 150.00),
        ("08/08/2026", 142.37),
        ("08/09/2026", 158.10),
        ("09/10/2026", 131.55),
    )
    assert r is not None and not r.fixed
    assert r.amount_cents == 142_37  # a mediana das três últimas
    assert r.previous_cents is None  # conta variável não tem "reajuste"


def test_valor_variavel_precisa_de_quatro_meses():
    # Três gastos parecidos num mês cada podem ser coincidência (padaria, farmácia).
    assert _detect(("08/08/2026", 142.37), ("08/09/2026", 158.10), ("09/10/2026", 131.55)) is None


def test_pagamento_alguns_dias_antes_ou_depois_continua_mensal():
    # Boleto que vence dia 10 pago dia 8, 13 e 10 (fim de semana, esquecimento).
    r = _detect(("08/08/2026", 68.90), ("13/09/2026", 68.90), ("10/10/2026", 68.90))
    assert r is not None and r.fixed


def test_varias_compras_no_mes_nao_sao_assinatura():
    r = _detect(
        ("03/09/2026", 23.10),
        ("20/09/2026", 18.40),
        ("04/10/2026", 31.00),
        ("19/10/2026", 22.80),
    )
    assert r is None


def test_mercado_uma_vez_por_mes_com_valores_diferentes_nao_e_conta_fixa():
    r = _detect(("12/08/2026", 180.00), ("10/09/2026", 420.00), ("11/10/2026", 250.00))
    assert r is None


def test_duas_cobrancas_iguais_ao_centavo_ja_contam():
    r = _detect(("15/09/2026", 119.90), ("15/10/2026", 119.90))
    assert r is not None and r.charges == 2


def test_duas_cobrancas_diferentes_nao_bastam():
    assert _detect(("15/09/2026", 52.00), ("15/10/2026", 47.00)) is None


def test_uma_cobranca_so_nao_e_assinatura():
    assert _detect(("15/10/2026", 119.90)) is None


def test_cobranca_que_nao_veio_fica_atrasada():
    r = _detect(
        ("15/08/2026", 119.90),
        ("15/09/2026", 119.90),
        reference=date(2026, 10, 25),
    )
    assert r.next_date == date(2026, 10, 15)
    assert r.late and r.days_late == 10


def test_poucos_dias_depois_do_previsto_ainda_nao_e_atraso():
    r = _detect(
        ("15/08/2026", 119.90),
        ("15/09/2026", 119.90),
        reference=date(2026, 10, 18),
    )
    assert not r.late


def test_assinatura_parada_ha_mais_de_um_mes_sai_da_lista():
    r = _detect(
        ("15/06/2026", 119.90),
        ("15/07/2026", 119.90),
        ("15/08/2026", 119.90),
        reference=date(2026, 11, 1),
    )
    assert r is None


def test_mes_pulado_no_meio_recomeca_a_contagem():
    # Junho e julho, nada em agosto, e de setembro a novembro de novo: vale a sequência nova.
    r = _detect(
        ("10/06/2026", 21.90),
        ("10/07/2026", 21.90),
        ("10/09/2026", 21.90),
        ("10/10/2026", 21.90),
        ("10/11/2026", 21.90),
    )
    assert r.charges == 3


def test_proxima_cobranca_no_dia_31_vira_o_ultimo_dia_do_mes():
    assert _next_charge(date(2027, 1, 31), 31) == date(2027, 2, 28)
    assert _next_charge(date(2026, 12, 5), 5) == date(2027, 1, 5)


# --- Pela API -----------------------------------------------------------------------------------


def _extrato(*rows: tuple[str, float, str]) -> bytes:
    lines = ["Data,Valor,Identificador,Descrição"]
    lines += [f"{d},{v:.2f},id{i},{desc}" for i, (d, v, desc) in enumerate(rows)]
    return ("\n".join(lines) + "\n").encode()


def _import(client, csv: bytes) -> None:
    response = client.post("/api/imports", files={"file": ("extrato.csv", csv, "text/csv")})
    assert response.status_code == 200, response.text


NETFLIX = "Compra no débito - NETFLIX.COM"
UBER = "Compra no débito - UBER *TRIP"
ACADEMIA = "Compra no débito - SMART FIT"


def test_lista_total_mensal_e_o_que_ainda_vai_cair(client):
    _import(
        client,
        _extrato(
            ("10/08/2026", -44.90, NETFLIX),
            ("10/09/2026", -44.90, NETFLIX),
            ("10/10/2026", -44.90, NETFLIX),
            ("25/08/2026", -119.90, ACADEMIA),
            ("25/09/2026", -119.90, ACADEMIA),
            ("02/10/2026", -23.00, UBER),
            ("14/10/2026", -18.00, UBER),
            ("20/10/2026", 5000.00, "Transferência recebida - Salário"),
        ),
    )
    body = client.get("/api/recurring").json()
    assert body["reference_date"] == "2026-10-20"
    items = {i["name"]: i for i in body["items"]}
    assert set(items) == {"NETFLIX.COM", "SMART FIT"}  # nem Uber nem salário
    assert items["NETFLIX.COM"]["category"]["name"] == "Assinaturas"
    assert body["monthly_total_cents"] == 44_90 + 119_90
    # Até 20/10, a Netflix de outubro já caiu; a academia (dia 25) ainda vai cair.
    assert body["upcoming_this_month_cents"] == 119_90


def test_nao_e_assinatura_sai_do_total_e_pode_ser_desfeito(client):
    _import(
        client,
        _extrato(
            ("10/08/2026", -44.90, NETFLIX),
            ("10/09/2026", -44.90, NETFLIX),
            ("10/10/2026", -44.90, NETFLIX),
        ),
    )
    key = client.get("/api/recurring").json()["items"][0]["merchant_key"]

    assert client.post("/api/recurring/dismissals", json={"merchant_key": key}).status_code == 204
    client.post("/api/recurring/dismissals", json={"merchant_key": key})  # repetir não duplica
    body = client.get("/api/recurring").json()
    assert body["items"][0]["dismissed"] is True
    assert body["monthly_total_cents"] == 0

    assert client.delete(f"/api/recurring/dismissals/{key}").status_code == 204
    body = client.get("/api/recurring").json()
    assert body["items"][0]["dismissed"] is False
    assert body["monthly_total_cents"] == 44_90


def test_sem_extrato_nao_ha_nada(client):
    body = client.get("/api/recurring").json()
    assert body == {
        "reference_date": None,
        "monthly_total_cents": 0,
        "upcoming_this_month_cents": 0,
        "items": [],
    }


def test_dados_de_exemplo_acham_as_contas_do_mes_e_nada_alem(client):
    _import(client, build_demo_csv(today=date(2026, 11, 19)))
    names = {i["name"] for i in client.get("/api/recurring").json()["items"]}
    assert names == {
        "Aluguel Imobiliária Lar",
        "ENEL Distribuição SP",
        "SABESP",
        "NETFLIX.COM",
        "Spotify",
        "Vivo Fibra Internet",
        "SMART FIT",
    }


def test_cada_um_descarta_so_o_seu(two_users):  # noqa: F811
    ana, beto = two_users
    csv = _extrato(
        ("10/08/2026", -44.90, NETFLIX),
        ("10/09/2026", -44.90, NETFLIX),
        ("10/10/2026", -44.90, NETFLIX),
    )
    for client in (ana, beto):
        _import(client, csv)
    key = ana.get("/api/recurring").json()["items"][0]["merchant_key"]
    ana.post("/api/recurring/dismissals", json={"merchant_key": key})

    assert ana.get("/api/recurring").json()["items"][0]["dismissed"] is True
    assert beto.get("/api/recurring").json()["items"][0]["dismissed"] is False
