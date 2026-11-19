NUBANK_CSV = (
    "Data,Valor,Identificador,Descrição\n"
    "01/10/2026,-45.90,a,Compra no débito - IFD*IFOOD\n"
    "02/10/2026,-30.00,b,Compra no débito - SumUp *ATELIE DONA RITA\n"
    "03/10/2026,-120.00,c,Pix enviado - Maria Oliveira\n"
    "05/10/2026,6500.00,d,Transferência recebida - Salário ACME\n"
    "10/09/2026,-50.00,e,Compra no débito - SumUp *ATELIE DONA RITA\n"
).encode()


def _upload(client, content=NUBANK_CSV, name="extrato.csv"):
    return client.post("/api/imports", files={"file": (name, content, "text/csv")})


def _category_id(client, name):
    return next(c["id"] for c in client.get("/api/categories").json() if c["name"] == name)


def test_health(client):
    body = client.get("/api/health").json()
    assert body == {
        "status": "ok",
        "llm_provider": "fake",
        "llm_model": "fake-1",
        "llm_available": True,
    }


def test_importacao_responde_na_hora_e_llm_roda_em_segundo_plano(client, fake_llm):
    fake_llm.answers = {"maria": ("Transferências", 0.8)}
    first = _upload(client).json()
    assert first["imported"] == 5
    # Na resposta: só memória e regras. As 3 pendentes vão para a LLM depois.
    assert first["categorization"] == {"memory": 0, "rule": 2, "llm": 0, "none": 3}
    assert first["llm_queued"] == 3

    # O TestClient executa as background tasks antes de devolver a resposta.
    status = client.get("/api/transactions/categorize/status").json()
    assert status == {"running": False, "pending": 2, "last_categorized": 1, "last_error": None}
    maria = client.get("/api/transactions", params={"search": "Maria"}).json()["items"][0]
    assert maria["categorized_by"] == "llm"
    assert maria["category"]["name"] == "Transferências"


def test_importacao_sem_llm_nao_enfileira(client, fake_llm):
    fake_llm.fail = True
    assert _upload(client).json()["llm_queued"] == 0


def test_deduplicacao(client):
    first = _upload(client).json()
    assert first["imported"] == 5

    second = _upload(client).json()
    assert second["imported"] == 0
    assert second["duplicates"] == 5


def test_arquivo_invalido_retorna_422(client):
    response = _upload(client, b"isso nao e um extrato", "x.csv")
    assert response.status_code == 422


def test_correcao_aprende_e_aplica_em_semelhantes(client):
    _upload(client)
    pending = client.get("/api/transactions", params={"uncategorized": True}).json()
    atelie = next(t for t in pending["items"] if "ATELIE" in t["description"])
    lazer = _category_id(client, "Lazer")

    result = client.patch(f"/api/transactions/{atelie['id']}", json={"category_id": lazer})
    assert result.status_code == 200
    assert result.json()["transaction"]["categorized_by"] == "manual"
    assert result.json()["similar_updated"] == 1  # a outra visita ao ateliê

    # Próxima importação do mesmo estabelecimento usa a memória, sem chamar regra/LLM.
    new_csv = b"Data,Valor,Descricao\n01/11/2026,-35.00,SumUp *ATELIE DONA RITA\n"
    imported = _upload(client, new_csv, "novembro.csv").json()
    assert imported["categorization"]["memory"] == 1


def test_acerto_em_producao_conta_as_correcoes(client, fake_llm):
    fake_llm.answers = {"maria": ("Transferências", 0.8), "atelie": ("Mercado", 0.4)}
    _upload(client)

    antes = client.get("/api/dashboard/accuracy").json()
    assert antes["total"] == {"suggested": 5, "corrected": 0, "accuracy": 1.0}
    assert antes["rule"]["suggested"] == 2  # iFood e salário
    assert antes["llm"]["suggested"] == 3  # Maria e as duas idas ao ateliê
    assert antes["llm_low_confidence"]["suggested"] == 2  # ateliê, com 40%
    assert antes["since"] is not None

    items = client.get("/api/transactions").json()["items"]
    by_desc = {t["description"]: t for t in items}
    atelie = next(t for t in items if "ATELIE" in t["description"])
    ifood = by_desc["Compra no débito - IFD*IFOOD"]
    maria = by_desc["Pix enviado - Maria Oliveira"]

    # Corrigir uma ida ao ateliê corrige a outra também: as duas sugestões estavam erradas.
    client.patch(
        f"/api/transactions/{atelie['id']}", json={"category_id": _category_id(client, "Lazer")}
    )
    # Escolher a mesma categoria que a regra deu não é correção.
    client.patch(f"/api/transactions/{ifood['id']}", json={"category_id": ifood["category"]["id"]})
    # Apagar a categoria é rejeitar a sugestão.
    client.patch(f"/api/transactions/{maria['id']}", json={"category_id": None})

    depois = client.get("/api/dashboard/accuracy").json()
    assert depois["total"] == {"suggested": 5, "corrected": 3, "accuracy": 0.4}
    assert depois["rule"] == {"suggested": 2, "corrected": 0, "accuracy": 1.0}
    assert depois["llm"] == {"suggested": 3, "corrected": 3, "accuracy": 0.0}
    assert depois["llm_low_confidence"] == {"suggested": 2, "corrected": 2, "accuracy": 0.0}
    assert depois["memory"] == {"suggested": 0, "corrected": 0, "accuracy": None}


def test_acerto_em_producao_sem_dados(client):
    body = client.get("/api/dashboard/accuracy").json()
    assert body["since"] is None
    assert body["total"] == {"suggested": 0, "corrected": 0, "accuracy": None}


def test_recategorizar_pendentes(client, fake_llm):
    _upload(client)  # a LLM falsa ainda não sabe responder nada: tudo fica pendente
    fake_llm.answers = {"maria": ("Transferências", 0.9), "atelie": ("Lazer", 0.9)}
    response = client.post("/api/transactions/categorize")
    assert response.status_code == 202
    assert response.json() == {"queued": 3}
    assert client.get("/api/transactions/categorize/status").json()["pending"] == 0


def test_recategorizar_sem_llm_retorna_503(client, fake_llm):
    fake_llm.fail = True
    assert client.post("/api/transactions/categorize").status_code == 503


def test_criar_transacao_manual(client):
    response = client.post(
        "/api/transactions",
        json={"date": "2026-10-15", "description": "Uber para o trabalho", "amount_cents": -2500},
    )
    assert response.status_code == 201
    assert response.json()["category"]["name"] == "Transporte"


def test_dashboard(client):
    _upload(client)
    summary = client.get("/api/dashboard/summary", params={"month": "2026-10"}).json()
    assert summary["income_cents"] == 650000
    assert summary["expense_cents"] == 4590 + 3000 + 12000
    assert summary["balance_cents"] == 650000 - 19590
    assert summary["transaction_count"] == 4
    assert summary["monthly"][-2:] == [
        {"month": "2026-09", "income_cents": 0, "expense_cents": 5000},
        {"month": "2026-10", "income_cents": 650000, "expense_cents": 19590},
    ]
    names = [c["name"] for c in summary["expenses_by_category"]]
    assert "Alimentação" in names and "Sem categoria" in names


def test_dashboard_usa_ultimo_mes_com_dados(client):
    _upload(client)
    assert client.get("/api/dashboard/summary").json()["month"] == "2026-10"


def test_demo(client):
    body = client.post("/api/demo").json()
    assert body["imported"] > 50
    assert body["categorization"]["rule"] > body["categorization"]["none"]
