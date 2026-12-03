# 🧾 Finanças: lançamento automático de notas fiscais e cupons

Sistema para pequenas empresas que **substitui a planilha preenchida à mão**: você envia o XML
da NF-e ou a foto do cupom fiscal, e o lançamento da despesa é feito sozinho, com fornecedor,
itens, categorias e validação dos valores. O que não fecha vai para revisão, com o problema
apontado. No fim do mês, exporta tudo para Excel.

Tudo roda **sem custo e localmente**: OCR e modelo de linguagem (Ollama) na própria máquina,
sem API paga, e os documentos fiscais não saem do computador.

O sistema tem duas áreas, com dados e **categorias separados**:

- **Empresa**: notas, cupons, planilha da empresa, funcionários e Power BI. Categorias como
  "Materiais e manutenção", "Fretes e entregas" e "Receita de vendas".
- **Pessoal**: extrato bancário, dashboard e assistente. Categorias como "Salário" e "Renda extra".

Gastos do dia a dia (Alimentação, Transporte, Contas e serviços...) valem nas duas áreas. A
separação existe porque misturar as listas derrubou o acerto da IA (veja
[Avaliação da IA](#avaliação-da-ia)).

![CI](https://github.com/isabellymaciel0809/financas/actions/workflows/ci.yml/badge.svg)

![Visão geral: receitas, despesas, alerta de gasto fora do padrão e origem de cada categoria](docs/img/dashboard.png)

| Lançamentos da empresa | Revisão: o que não fecha é apontado |
|---|---|
| ![Lista de lançamentos com status Confirmado e Revisar](docs/img/lancamentos.png) | ![Revisão de uma nota cuja soma dos itens não bate com o total](docs/img/revisao.png) |
| **Extrato categorizado** (com a origem: regra, memória ou IA) | **Assistente** (consulta os dados por ferramentas) |
| ![Extrato bancário com a categoria e a origem de cada transação](docs/img/extrato.png) | ![Assistente respondendo os 5 maiores gastos do mês](docs/img/assistente.png) |

<sub>Prints do app rodando no Docker com o Ollama (`qwen2.5:3b`), só com dados fictícios.</sub>

## Funcionalidades

### Lançamentos de despesa
- **XML de NF-e/NFC-e**: leitura exata do layout nacional 4.00, com proteção contra XML malicioso.
- **Foto de cupom (NFC-e)**: QR Code → OCR local → leitor por padrões → validação.
- **Lançamento manual**: aluguel, serviço sem nota, folha de pagamento, benefícios.
- **Funcionários**: lançamentos ligados a funcionários (folha, benefícios) e **reembolsos** de
  despesas pagas por eles, com o total a devolver para cada um.
- **Validações automáticas**: soma dos itens = total, quantidade de itens, quantidade × unitário,
  dígitos verificadores de CNPJ e chave de acesso, e **nota duplicada** pela chave de acesso.
- **Revisão** com a foto ao lado dos dados extraídos e a soma conferida enquanto se edita.
- **Categorias por item** com a mesma cascata da IA (memória → regras → LLM); cada correção vira
  memória para as próximas notas.
- **Integração com a planilha que a empresa já usa**, nos dois sentidos:
  - *Carregar*: o histórico da planilha vira lançamentos no sistema (a tabela é encontrada
    sozinha, mesmo com título acima; reimportar não duplica).
  - *Atualizar*: envia-se a planilha atual e recebe-se o mesmo arquivo com os lançamentos novos.
    Abas, formatação e totais são preservados: as linhas entram antes da linha de TOTAL, e
    fórmulas como `=SOMA(G4:G20)` são estendidas. Linhas que já estão lá não se repetem.
- **Power BI**: fonte de dados (`/api/bi/lancamentos.json`) com todos os itens e dimensões
  prontas, atualizada com um clique. Consulta Power Query e medidas DAX de DRE em
  [`docs/power-bi.md`](docs/power-bi.md).
- **Tela de itens**: todos os itens de todas as notas numa tabela, com filtros (mês, proposta,
  tipo, categoria, busca), totais por tipo e por categoria e exportação do que está filtrado.
  Responde "quanto gastei de tubo de cobre este mês?" ou "quais materiais foram para a P-123?".
- **Proposta/obra e Tipo** (Custo, Despesas, Estoque, Receita, Caixa) em cada lançamento: o
  material comprado para uma obra vira custo daquela proposta.
- **Exportação para Excel no formato da planilha da empresa** (`Data | Mês | Cliente/Fornecedor |
  Proposta | Descrição | Tipo | Valor (R$)`, uma linha por item), com abas de **resultado por
  proposta** (receitas − custos), totais por categoria, reembolsos e conferência das notas.
- **Fila em segundo plano**: o envio responde na hora; a leitura acontece depois. Se o servidor
  reiniciar no meio, as notas em "Processando" e as transações esperando a LLM continuam
  sozinhas ao iniciar (o estado da fila fica no banco, não só na memória).
- **Aviso de divergência com a planilha**: se uma linha não pode ser lançada (ex.: sem data), mas
  a planilha soma o valor nos totais dela, a importação diz a linha, o valor e o mês afetado.

### Login e dados individuais
- **Cada pessoa tem o próprio organizador**: lançamentos, extrato, funcionários, categorias
  criadas, memória de correções e Power BI. Ninguém vê, altera ou apaga os dados de outra pessoa,
  nem acertando o número de um lançamento na URL.
- O isolamento é **central** ([`app/tenancy.py`](backend/app/tenancy.py)): toda consulta de uma
  sessão logada recebe `user_id = X` automaticamente (eventos do SQLAlchemy), e toda linha nova
  recebe o dono. Assim, uma rota nova não "esquece" de filtrar. As filas em segundo plano
  (leitura de notas, LLM) processam cada arquivo em nome do dono dele, e cada pessoa só vê o
  andamento e o resultado da fila para os próprios arquivos.
- Usuário e senha em todas as rotas de dados. Senhas com **scrypt** e sal; a sessão é um cookie
  `HttpOnly` e `SameSite=Lax`, e o banco guarda só o hash do token.
- **Primeiro acesso**: sem nenhum usuário, a tela pede para criar a conta, e o que já estava no
  sistema fica com ela. Essa primeira conta **administra o sistema**: só ela cadastra outras
  pessoas, em **Minha conta**, e elas começam com o organizador vazio.
- **Limite de tentativas**: 5 senhas erradas em 15 minutos bloqueiam aquele usuário, e 30 erros
  bloqueiam o IP (quem testa muitos usuários). O bloqueio vale também para o Power BI e para
  usuários que não existem, para não revelar quem existe. O limite por IP é alto de propósito: no
  Docker, todas as pessoas chegam ao app com o mesmo IP. Os erros ficam **no banco**, então o
  limite vale para todos os processos do servidor e continua valendo depois de um reinício.
- **Power BI** entra com login *Básico* (o mesmo usuário e senha), já que não guarda cookie.
- Trocar a senha encerra as sessões abertas em outros aparelhos. Esqueceu a senha?
  `python scripts/usuario.py NOME` (dentro de `backend/`) cria o usuário ou troca a senha;
  com `--admin`, também dá acesso de administração.

### Finanças a partir do extrato bancário
- **Importação de extratos** do Nubank (conta e cartão), Banco Inter, CSVs genéricos e **OFX**,
  com detecção automática do formato, de separador decimal brasileiro (`1.234,56`) e da codificação.
- **Deduplicação**: reimportar o mesmo extrato não duplica nada, mas duas compras idênticas no
  mesmo dia continuam sendo duas.
- **Categorização em cascata** (memória → regras → LLM), com a origem e a confiança de cada
  categoria visíveis na interface.
- **Aprendizado com correções**: ao trocar a categoria de uma transação, o app memoriza o
  estabelecimento e aplica a escolha às compras semelhantes, passadas e futuras.
- **Assistente em linguagem natural**: "quanto gastei com alimentação nos últimos 3 meses?",
  "quais foram meus 5 maiores gastos?". A LLM consulta os dados por meio de ferramentas, e a
  interface mostra quais consultas foram feitas.
- **Dashboard** com receitas, despesas, saldo, gastos por categoria, evolução mensal e a taxa de
  automação da categorização.
- **Gastos fora do padrão**: o dashboard avisa quando uma categoria passa muito da média dos
  meses anteriores ("Compras: R$ 1.426,47, 823% acima da média"). É uma regra fixa, sem LLM:
  50% acima da média **e** pelo menos R$ 50 a mais (para R$ 12 contra R$ 8 não virar alerta),
  e a média conta só os meses em que houve movimento, então quem começou a usar o app no mês
  passado não tem meses vazios contados como "gastou zero".
- **Lançamento por texto**: "gastei 45 no mercado ontem" ou "recebi 300 de freela dia 5" viram
  uma prévia editável, salva só quando você confirma. Veja [Lançamento por texto](#lançamento-por-texto).
- **Assinaturas e contas fixas** encontradas no extrato, com o total por mês, reajustes e
  cobranças que não vieram. Veja [Assinaturas e contas fixas](#assinaturas-e-contas-fixas).
- **Dados de exemplo** com um clique, para conhecer o app sem precisar do seu extrato.

### Assinaturas e contas fixas

![Tela de assinaturas: total por mês, aviso de reajuste e de cobrança atrasada, e a lista de cobranças mensais](docs/img/assinaturas.png)

A tela mostra quanto das despesas já está comprometido todo mês (Netflix, aluguel, luz,
academia) e avisa quando algo muda: "DISNEY PLUS: reajuste de R$ 33,90 para R$ 43,90" ou "a
cobrança prevista para dia 24 ainda não apareceu. Foi cancelada?".

É uma **regra fixa, sem LLM**, pelo mesmo motivo dos alertas de gasto: o valor precisa estar
certo e a regra precisa ser fácil de explicar ([`services/recurring.py`](backend/app/services/recurring.py)).

- Do último pagamento para trás, vale a sequência de cobranças do mesmo estabelecimento com
  **25 a 35 dias** entre uma e outra. Duas compras a menos de 25 dias (Uber, iFood) quebram a
  sequência: não é mensal.
- Valor igual (até 2% ou R$ 0,10 de diferença) é **assinatura**; valor parecido, como a conta de
  luz, é **conta de valor variável** e entra pela mediana dos últimos meses. Se o valor mudou de
  patamar na última cobrança, aparece o **reajuste**, uma vez só.
- São precisas **3 cobranças**, ou 2 iguais ao centavo (assinatura nova). Conta de valor
  variável precisa de 4: três gastos parecidos, um por mês, ainda podem ser coincidência, como
  o mercado.
- A data de referência é a **última transação do extrato**, não a de hoje: quem importou o
  extrato até o dia 12 não vê a cobrança do dia 15 como atrasada.
- O que não for assinatura sai do total com **"Não é assinatura"** (por usuário, pode ser desfeito).

Limitações conhecidas: assinatura anual não é detectada, e duas assinaturas do mesmo
estabelecimento (YouTube Premium e Google One, ambos "google") atrapalham uma à outra.

## Leitura de notas e cupons

```mermaid
flowchart LR
    X[XML NF-e] --> P[Leitura exata do XML]
    F[Foto do cupom] --> Q[QR Code<br/>chave de acesso]
    F --> O[OCR local<br/>RapidOCR]
    O --> R[Leitor por padrões<br/>do DANFE NFC-e]
    P --> V{Validações}
    Q --> V
    R --> V
    V --> C[Categorias por item<br/>memória → regras → LLM]
    C -- tudo fecha --> OK[Confirmado]
    C -- algo não fecha --> REV[Revisar<br/>com o problema apontado]
```

**Por que um leitor por padrões em vez de pedir tudo à LLM?** Testado com uma foto real de cupom
(23 itens) e `qwen2.5:3b` na CPU, a extração por LLM **passou de 30 minutos e não terminou**: o
modelo entra em loop com linhas repetidas (o cupom tinha 10 itens idênticos). O layout do DANFE
NFC-e é padronizado, então o leitor por padrões resolve em milissegundos. A LLM ficou para o que
faz bem e rápido, categorizar itens curtos, e a extração por LLM continua disponível como
segunda tentativa opcional (`PHOTO_LLM_FALLBACK=true`), útil com um modelo rápido como o Claude.

Resultado na foto real (enviada por WhatsApp, com o QR Code ilegível):

| | |
|---|---|
| Itens lidos | 22 de 23, em ~10 s de OCR |
| Total | R$ 1.034,33, correto |
| Validação | "A soma dos itens não bate com o total: **faltam R$ 52,50**", exatamente o item que o OCR perdeu |
| Categorias | 17 itens por regras, todos certos; 4 pela LLM, genéricos ("Compras"); 1 ilegível, deixado para a revisão |
| Status | **Revisar**: nada errado foi lançado em silêncio |

Achados que viraram código:
- **Contexto ajuda a LLM:** "HANOMETRO" sozinho (OCR de "MANÔMETRO") virava *Transporte*; com
  "item de OCR comprado na FRIGELAR", deixou de ser absurdo.
- **Não pergunte o que não tem resposta:** item com descrição ilegível não vai para a LLM, que
  só chutaria.
- **`num_predict` na LLM:** um limite de tamanho na resposta impede que um loop trave a fila.
- **Regras tolerantes a OCR**, só para itens: "TUB0" → tubo, "FITAPUC10..." → fita.
- **SEFAZ-SP:** a consulta pública recusa conexões automatizadas, então o sistema não depende dela.

## Como a IA foi aplicada

```mermaid
flowchart LR
    A[Extrato CSV/OFX] --> B[Parser + normalização]
    B --> C{Memória<br/>do usuário}
    C -- conhecido --> OK[Categorizada]
    C -- novo --> D{Regras<br/>palavra-chave}
    D -- casou --> OK
    D -- sem pista --> E[LLM em segundo plano<br/>lotes + saída estruturada]
    E -- categoria válida --> OK
    E -- falhou / inválida --> P[Pendente para revisão]
    P -- usuário corrige --> M[(Memória)]
    M --> C
```

Decisões de projeto:

| Decisão | Por quê |
|---|---|
| **LLM como última etapa**, não como primeira | Etapas determinísticas são instantâneas, gratuitas e previsíveis. No extrato de exemplo, as regras resolvem ~85% das transações, e só o restante vai para o modelo. |
| **Saída estruturada (JSON Schema)** | As categorias entram no schema como `enum`, então o modelo não consegue inventar nomes. Mesmo assim, toda resposta é validada: índice inventado ou saída de dinheiro classificada como receita são descartados. |
| **LLM em segundo plano** | Numa CPU sem GPU o modelo leva alguns segundos por estabelecimento. A importação responde na hora (0,2 s no extrato de exemplo) com memória e regras, e a LLM roda depois; a interface avisa quando ela termina. |
| **Menos chamadas à LLM** | Compras repetidas no mesmo estabelecimento viram uma única pergunta, e decisões de importações anteriores são reaproveitadas. No extrato de exemplo, 9 pendentes viram 4 perguntas. |
| **Degradação graciosa** | Se a LLM estiver fora do ar, a importação continua com memória e regras, e a interface avisa. A IA melhora o app, mas o app não depende dela. |
| **Provedores plugáveis** | `LLM_PROVIDER=ollama` (padrão, local e gratuito), `anthropic` (Claude, opcional) ou `none`. Os provedores compartilham o mesmo prompt e o mesmo schema, e os testes usam um provedor falso determinístico. |
| **Rastreabilidade** | Cada transação guarda `categorized_by` (`memory`, `rule`, `llm`, `manual`) e a confiança, o que permite auditar e medir cada etapa. |
| **Valores em centavos (`int`)** | Evita erros de arredondamento de ponto flutuante em dinheiro. |

### Assistente com ferramentas (tool use)

Princípio: **a LLM só escolhe a intenção; o backend faz todo o resto.** Ela recebe quatro
ferramentas de leitura (`gastos`, `comparar_gastos`, `resumo_financeiro`, `evolucao_mensal`),
decide qual chamar e com quais filtros, e o backend executa a consulta em SQL e devolve os
valores prontos.

```mermaid
sequenceDiagram
    participant U as Usuário
    participant API as FastAPI
    participant LLM as LLM (Ollama)
    participant DB as Banco
    U->>API: "Quanto gastei com Uber nos últimos 3 meses?"
    API->>LLM: pergunta + definições das ferramentas
    LLM->>API: gastos(estabelecimento="uber", periodo="ultimos_3_meses")
    API->>DB: datas calculadas pelo backend, argumentos validados com Pydantic
    DB-->>API: total_gasto = "R$ 92,47"
    API->>LLM: resultado da ferramenta
    LLM-->>API: "Você gastou R$ 92,47 com Uber..."
    API->>API: checagem de fatos: R$ 92,47 veio de uma ferramenta? ✓
    API-->>U: resposta + consultas feitas + alertas
```

**Como o desenho chegou aqui (testado com `qwen2.5:3b` real).** A primeira versão dava à LLM
uma busca genérica com datas livres, e ela errou 2 de 3 perguntas: calculou o período errado,
listou o salário como "gasto" e copiou sinais negativos para a resposta. A segunda versão tirou
essas tarefas do modelo:

- **Períodos como opção fechada** (`este_mes`, `mes_passado`, `ultimos_3_meses`...): as datas são
  calculadas pelo backend, porque modelos pequenos erram aritmética de datas.
- **A ferramenta `gastos` só enxerga despesas** e devolve valores positivos já formatados
  ("R$ 1.800,00"). Não sobra conta para a LLM fazer.
- **Filtros de estabelecimento e de categoria separados**, com descrições que dizem quando usar
  cada um.

Com isso, o modelo escolheu a ferramenta e os filtros certos nas 5 perguntas testadas. Mas, em
uma delas, citou a descrição certa com um **valor inventado** (R$ 349,65 no lugar de R$ 261,66).
Por isso existe a **checagem de fatos**: todo valor em R$ da resposta precisa aparecer nos
resultados das ferramentas; se não aparecer, a interface mostra um alerta.

- Os argumentos são validados; um erro (categoria inexistente, período inválido) volta para a
  LLM como mensagem, para ela corrigir sozinha.
- Quando a pergunta diz o período com todas as letras, o backend o tira do texto, em vez de
  confiar no que o modelo mandou (ver a avaliação abaixo).
- As ferramentas são só de leitura. O loop tem limite de passos e o histórico, de tamanho.
- O loop do Ollama é testado com um servidor HTTP simulado (`httpx.MockTransport`), sem rede.

**Avaliação do assistente** ([`evals/run_assistant_eval.py`](backend/evals/run_assistant_eval.py)):
15 perguntas sobre o extrato de exemplo (12 escritas para o desenvolvimento e 3 que vieram do
conjunto de teste, explicado abaixo), cada uma com a consulta que a responde. O valor esperado
não é escrito à mão: o script roda essa consulta no banco. Para cada resposta, ele confere se a
consulta foi a certa (filtros equivalentes contam), se o valor aparece no texto, se a checagem de
fatos não achou valor inventado e se não há frase errada sobre o período.

```bash
cd backend
python -m evals.run_assistant_eval --provider ollama --model qwen2.5:3b
```

Cada correção foi medida sozinha, com o mesmo modelo e as mesmas 12 perguntas:

| `qwen2.5:3b` | 1ª medição | + Netflix | + período por extenso | + gasto por mês |
|---|---|---|---|---|
| **Respostas totalmente certas** | **75%** | **75%** | **83%** | **100%** |
| Consulta certa | 83% | 92% | 92% | 100% |
| Valor certo na resposta | 83% | 92% | 92% | 100% |
| Sem valor inventado | 92% | 92% | 100% | 100% |
| Sem frase errada sobre o período | 92% | 83% | 92% | 100% |

Os 3 erros da primeira medição, e o que cada um ensinou:

- **"Netflix nos últimos 3 meses"**: o modelo usou "Netflix" como *categoria*, a ferramenta
  recusou, e ele respondeu "não foram encontrados gastos". Era o erro mais perigoso, porque
  parecia uma resposta certa. Havia uma segunda causa escondida: o modelo mandava também
  `"mes": "2026-10"`, e o mês tinha prioridade, então mesmo com o filtro certo a resposta sairia
  de um mês só. Correções no backend:
  - nome que não é categoria, mas aparece nas descrições, vira busca por estabelecimento (com um
    aviso no resultado); se não aparece em lugar nenhum, o erro volta para a LLM como antes;
  - quando a pergunta diz o período ("nos últimos 3 meses", "em setembro", "mês passado"), o
    backend tira o período do próprio texto e ignora o do modelo. Se não diz, ou diz dois, quem
    decide é a LLM.
- **"Uber nos últimos 3 meses"**: consulta e valor certos, mas a resposta dizia "no último mês".
  A ferramenta devolvia só as datas ("01/09/2026 a 11/11/2026"); agora devolve também o nome
  ("últimos 3 meses (01/09/2026 a 11/11/2026)"), e o prompt pede para usá-lo.
- **"Quanto gastei por mês"**: o modelo usou `gastos`, que soma o período inteiro. Quando a
  pergunta diz "por mês", "mês a mês" ou "cada mês", e não há filtro, o backend responde com a
  evolução mensal. A primeira versão dessa correção revelou um erro novo: com receitas, despesas
  e saldo no resultado, **o modelo citou o saldo de cada mês como se fosse o gasto**. A checagem
  de fatos não pega esse tipo de erro, porque os valores existem no resultado, só que no campo
  errado. Agora, nesse caso, a ferramenta devolve só as despesas.

A avaliação refaz cada consulta do modelo como o app a executou, com essas correções; o
relatório guarda os argumentos que o modelo mandou.

> **Os números do desenvolvimento não são a nota do assistente.** Essas perguntas foram usadas
> para corrigir cada erro. A nota é a do conjunto de teste, abaixo.

**Conjunto de teste** ([`evals/assistente-teste.json`](backend/evals/assistente-teste.json)):
perguntas escritas pela dona do projeto, do jeito que ela digitaria no celular ("qto tive de
receita esse mes..."), sem ver as de desenvolvimento. Elas nunca são usadas para ajustar o
assistente; **se uma correção nascer de um erro delas, a pergunta passa para o conjunto de
desenvolvimento**. Por isso o conjunto começou com 12 perguntas e hoje tem 9.

Algumas perguntas não têm um valor pronto em nenhuma ferramenta ("últimos 2 meses", "média de
setembro a novembro"). Para elas, o esperado é a **soma ou a média de várias consultas**, e a
consulta do modelo conta como certa se trouxer o valor sozinha ou junto com as outras que ele fez.

```bash
python -m evals.run_assistant_eval --provider ollama --model qwen2.5:3b --conjunto teste
```

Na primeira rodada, o teste deu **58%** (7 de 12) contra 100% no desenvolvimento. Essa diferença
é o motivo de existir um conjunto de teste. O erro mais claro foi a **comparação entre meses (2
de 2 erradas)**: "em qual mês gastei mais, comparado com novembro?" e "quais gastos foram a mais
que no mês passado?". O modelo consultava um mês só, porque nenhuma ferramenta comparava
períodos e um modelo de 3B não faz duas consultas e uma conta.

#### Comparação entre períodos: a correção que nasceu do teste

- **`comparar_gastos`**: compara dois períodos e devolve os totais, a diferença ("R$ 708,13 a
  menos") e as categorias que aumentaram e diminuíram, já calculadas. Avisa quando o período
  ainda não terminou (11 dias de novembro contra outubro inteiro).
- **`evolucao_mensal`** passou a dizer o mês com mais e com menos despesas. Meses sem nenhum
  movimento (antes de começar a usar o app) não contam como "o mês que gastou menos".
- O backend reconhece a comparação pela pergunta ("a mais que no mês passado", "comparado com
  setembro", "em outubro ou em setembro?", "em qual mês gastei mais?") e escolhe os dois
  períodos: o citado é o "antes", ou o mais recente é o "agora" quando a pergunta cita dois.
- As duas perguntas de comparação passaram para o conjunto de desenvolvimento.

**Uma ferramenta a mais não é de graça.** A primeira versão dava `comparar_gastos` à LLM como
quarta ferramenta. As comparações saíram certas, mas o resto piorou:

| `qwen2.5:3b` | Desenvolvimento | Teste (mesmas perguntas) |
|---|---|---|
| Antes da comparação | 100% (12 de 12) | 7 de 10 |
| `comparar_gastos` visível para a LLM | **79%** (11 de 14) | **4 de 10** |
| `comparar_gastos` só pelo backend | **100%** (14 de 14) | **7 de 10** |

Com quatro ferramentas, o modelo passou a chamar `resumo_financeiro` para "quanto gastei este
mês?" e a escolher categorias erradas para Netflix e aluguel. Não era falta de contexto: o
prompt tinha 1.431 tokens, e o resultado foi o mesmo com `num_ctx` de 8.192. Era a ferramenta a
mais. A decisão veio do conjunto de desenvolvimento, e o de teste confirmou: a comparação ficou
só com o backend, e a LLM continua vendo as mesmas três ferramentas. Um teste garante isso.

A segunda rodada mostrou outro erro, este no código: "a coisa mais cara **que** comprei esse
mês" virava comparação, porque o padrão aceitava qualquer "mais ... que". Agora, depois do "que"
precisa vir um período ("que no mês passado"). Como a correção nasceu de uma pergunta do teste,
ela também passou para o desenvolvimento, onde continua errada por outro motivo: o modelo
entende "comprei" como a categoria *Compras* e responde a Amazon (R$ 1.299,00), não o aluguel
(R$ 1.800,00).

**Resultado atual:**

| `qwen2.5:3b` | Desenvolvimento (15) | **Teste (9)** |
|---|---|---|
| **Respostas totalmente certas** | 93% (14 de 15) | **78%** (7 de 9) |
| Consulta certa | 93% | 78% |
| Valor certo na resposta | 93% | 78% |
| Sem valor inventado | 100% | 100% |
| Sem frase errada sobre o período | 100% | 100% |

O teste subiu de 58% para 78% **porque as perguntas que erravam saíram dele**, não porque o
assistente melhorou nelas: nas mesmas 9 perguntas, a versão anterior também acertava 7. O que o
número mostra é que nada piorou. Os 2 erros que sobram:

- **"Quanto gastei com Uber nos últimos 2 meses?"**: o modelo inventa o período
  `ultimos_2_meses`, que não existe, e responde com a mensagem de erro. "Últimos 3 meses", que
  existe pronto, dá certo.
- **"Média de gasto mensal de setembro até novembro"**: o modelo pede o resumo de um período só e
  não chega à média. A checagem de fatos não pega esse tipo de erro quando o valor citado existe
  no resultado: só a métrica de valor certo mostra.

Não houve nenhum valor inventado nem frase errada sobre o período, e o petshop, que não existe
no extrato, foi respondido sem inventar valor. Com 9 perguntas, cada uma vale 11 pontos: o
número é uma indicação, não uma medida precisa. O próximo passo é escrever perguntas novas, de
preferência por outra pessoa.

### Lançamento por texto

A mesma cascata da categorização: **um leitor por padrões primeiro, a LLM só se ele não
entender**. Ele cobre as frases comuns na hora (valor com ou sem "R$", "1,5 mil", "ontem", "dia
5", "na sexta", "25/12"). A LLM entra quando o valor está por extenso ("netflix vinte e cinco") ou
quando há mais de um número sem "R$" ("2 pizzas por 80").

Testado com o `qwen2.5:3b` real, a primeira versão deixava a LLM decidir tudo e errou 3 de 7
frases: marcou "netflix vinte e cinco" como **receita**, ignorou o "sexta" de "no bar sexta" e
inventou a palavra "Vendendo" na descrição. A versão atual tira essas tarefas do modelo:

- **Data e tipo (despesa ou receita) são do backend**, pelas mesmas palavras-chave das regras.
  A LLM só devolve o valor e a descrição.
- **A descrição só pode ter palavras da frase**: o que o modelo inventa é descartado.
- **Checagem de fatos no valor**: se a frase tem números, o valor precisa ser um deles. Em "2
  pizzas por 80", o modelo respondeu 160 (calculou 2 × 80) e o backend recusou.
- **Avisos na prévia**: valor por extenso ou outros números na frase ("3 cafés de 7 reais": 7
  ou 21?) pedem para conferir.

Com isso, as 7 frases do teste saíram certas (ou com o aviso certo), em 4 a 11 s cada na CPU
quando a LLM é usada e na hora quando o leitor por padrões resolve.

## Avaliação da IA

Não basta chamar uma LLM: é preciso medir se ela acerta. O diretório [`backend/evals/`](backend/evals/)
tem dois conjuntos de transações rotuladas à mão, com casos difíceis de propósito (estornos,
maquininhas, siglas, nomes de pessoas), e um script que roda o **mesmo pipeline do app** e mede
cada etapa:

- `dataset.csv` (**desenvolvimento**, 153 transações): usado para ajustar as regras e o prompt.
- `teste.csv` (**teste**, 67 transações): nenhum estabelecimento em comum com o outro (um teste
  garante isso) e **nunca** usado para ajustar nada. É ele que mede o que o app faz com
  transações novas.

```bash
cd backend
python -m evals.run_eval                                    # só regras
python -m evals.run_eval --provider ollama --model qwen2.5:3b
python -m evals.run_eval --provider ollama --model qwen2.5:3b --dataset evals/teste.csv
```

| Configuração | Acerto de ponta a ponta | Pendentes | LLM: acerto no que as regras não resolveram |
|---|---|---|---|
| Só regras (145 transações) | 69,0% | 45 | — |
| Regras + `qwen2.5:3b`, prompt inicial | 73,8% | 27 | 15,6% |
| Regras + `qwen2.5:3b`, prompt revisado | 88,3% | 2 | 62,2% |
| Com "Cuidados pessoais" (153 transações) | **88,2%** | **4** | **61,7%** |

No conjunto de **teste** (o número que vale para transações novas):

| Configuração | Acerto de ponta a ponta | Regras: cobertura | LLM: acerto no que as regras não resolveram |
|---|---|---|---|
| Só regras (61 transações) | 49,2% | 49,2% | — |
| Regras + `qwen2.5:3b` | 82,0% | 49,2% | 64,5% |
| Com "Cuidados pessoais" (67 transações) | **82,1%** | 49,3% | **64,7%** |

As regras acertam 100% quando se aplicam nos dois conjuntos, mas cobrem bem menos transações
novas (49% contra 69%): foram escritas olhando o conjunto de desenvolvimento. A LLM se sai igual
nos dois (62% e 64%), então generaliza. Medido em um notebook com Intel i5 de 8ª geração, 8 GB de
RAM e sem GPU: cerca de 4 minutos para as 45 transações que chegam à LLM.

O que a avaliação mostrou:

1. **Dois bugs nas regras** ("UBER EATS" virava Transporte, "MERCADO PAGO \*LOJA" virava Mercado).
   Foram corrigidos, viraram testes de regressão, e o CI falha se alguma regra voltar a errar.
2. **O prompt inicial era ruim para um modelo pequeno.** A LLM respondia só 18 de 45 transações,
   e quase tudo como "Outros". A revisão foi: uma descrição curta por categoria, categorias como
   `enum` no schema, sinal escrito por extenso ("saída de R$ 150,00"), "Outros" só como último
   recurso e lotes de 10 em vez de 25. O acerto da LLM foi de 15,6% para 62,2%.
3. **A confiança informada pelo modelo não serve.** Ele diz ≥ 60% de confiança inclusive quando
   erra, então ela não é usada para decidir o que revisar.
4. **Uma regressão que nenhum teste pegou.** Quando as categorias de empresa entraram no
   sistema, a LLM do extrato passou a vê-las e o acerto dela caiu de 62,2% para 51,1% ("Venda
   OLX" virava *Receita de vendas*, "SAQUE BANCO24HORAS" virava *Fretes e entregas*). Os testes
   não notaram porque a avaliação com LLM não roda no CI. A correção foi dar a cada categoria
   um escopo (pessoal, empresa ou ambos) e o acerto voltou a 62,2%. Agora testes com um
   provedor falso, que rodam no CI, verificam que o extrato nunca recebe categorias de empresa.
5. **Uma categoria nova, medida antes e depois.** Barbearia e salão caíam em "Lazer" ou
   "Outros". Antes de criar "Cuidados pessoais", a avaliação foi rodada para ter a linha de
   base; depois, os casos novos entraram nos dois conjuntos (lojas diferentes em cada um), e as
   regras foram escritas só com termos genéricos e as lojas do conjunto de desenvolvimento. No
   teste, os 61 casos antigos não pioraram (50 → 51 certos) e 4 dos 6 novos acertaram. Os
   dois erros são marcas de cosméticos (Natura, Eudora) que a LLM pôs em *Saúde*; como estão
   no conjunto de teste, ficaram sem ajuste.

> **Limitação:** os dois conjuntos foram rotulados pela mesma pessoa, e o de teste ainda é
> pequeno (67 transações): uma transação a mais ou a menos muda o acerto em 1,5 ponto.

### Comparação de modelos: por que o `qwen2.5:3b`

As mesmas avaliações, no mesmo notebook (i5 de 8ª geração, 8 GB de RAM, sem GPU), com um modelo
com metade do tamanho:

| | `qwen2.5:1.5b` | `qwen2.5:3b` |
|---|---|---|
| Tamanho | 1,0 GB | 1,9 GB |
| **Categorização, teste: acerto de ponta a ponta** (só regras: 49,3%) | 65,7% | **82,1%** |
| Categorização, teste: LLM no que as regras não resolveram | 32,4% | **64,7%** |
| Categorização, desenvolvimento: acerto de ponta a ponta | 72,5% | **88,2%** |
| Categorização: tempo por transação que chega à LLM | **3,6 s** | 7,2 s |
| **Assistente, teste: respostas totalmente certas** | 67% (6 de 9) | **78%** (7 de 9) |
| Assistente, desenvolvimento | 80% (12 de 15) | **93%** (14 de 15) |
| Assistente: tempo por pergunta (teste, mesma rodada) | **17 s** | 33 s |
| Assistente: valor inventado | 1, apontado pela checagem de fatos | nenhum |

Como o 1.5B erra:

- **Categorização**: quase tudo vira "Outros" (22 dos 42 erros no desenvolvimento), o mesmo erro
  do prompt inicial com o 3B. No teste, ele soma 16 pontos às regras; o 3B soma 33.
- **Assistente**: a primeira medição deu só 22% no teste e 27% no desenvolvimento, porque ele
  **escrevia a chamada da ferramenta como texto** (`{"name": "gastos", "arguments": {...}}`) em
  vez de usar o campo de chamadas do Ollama. Nenhuma consulta era feita e o JSON virava a
  resposta, embora várias chamadas estivessem certas (`Moradia` deste mês para "quanto paguei de
  aluguel"). O backend passou a aceitar esse formato: se a resposta inteira é uma chamada para
  uma ferramenta oferecida, ela é executada, com a mesma validação de sempre. Com isso, o 1.5B
  subiu para os números da tabela, e o 3B não mudou. A evidência veio do conjunto de
  desenvolvimento, que tinha o mesmo problema.
- **Valor inventado**: numa pergunta de média, ele deu "R$ 1.852,36", um valor que não veio de
  nenhuma consulta. É para isso que existe a checagem de fatos: no app, essa resposta sai com um
  alerta.

O `qwen2.5:3b` continua o padrão. Na categorização, o 1.5B acerta metade do que o 3B acerta onde
a LLM decide, e a velocidade a mais pouco importa, porque ela roda em segundo plano. No
assistente, a diferença é menor (6 contra 7 de 9) e o 1.5B responde na metade do tempo, então
ele é uma opção para máquinas mais fracas (`OLLAMA_MODEL=qwen2.5:1.5b`), com mais erros e um
valor inventado a cada nove perguntas. Os tempos variam entre rodadas conforme a carga da
máquina; por isso a comparação usa a mesma rodada para os dois modelos. Um modelo maior (7B) não foi medido:
ele ocupa cerca de 4,7 GB, e nesta máquina sobra pouco mais de 1 GB de RAM livre.

```bash
python -m evals.run_eval --provider ollama --model qwen2.5:1.5b --dataset evals/teste.csv
python -m evals.run_assistant_eval --provider ollama --model qwen2.5:1.5b --conjunto teste
```

### Acerto em produção, medido pelas correções

Os conjuntos rotulados medem o acerto antes de entregar. No uso real, quem rotula é a própria
pessoa: cada correção dela é um erro da IA. Antes, a correção sobrescrevia `categorized_by` com
`manual` e a sugestão original se perdia. Agora cada transação guarda a **primeira sugestão
automática** (categoria, etapa e confiança) em colunas próprias, que nada sobrescreve. Uma
sugestão conta como erro quando a categoria atual é outra. Depois da importação, só uma ação da
pessoa muda a categoria: a correção, a categoria apagada ou a correção de outra transação do
mesmo estabelecimento, que vale para as duas.

O dashboard mostra o acerto geral e por etapa (regras, IA e memória), com uma linha à parte para
as sugestões da IA com confiança abaixo de 60%, as que aparecem no filtro "Só o que precisa de
revisão" ([`app/services/accuracy.py`](backend/app/services/accuracy.py), `GET /api/dashboard/accuracy`).

Os limites, que o próprio card explica:

- **É um teto.** O que a pessoa nunca conferiu conta como certo. Com poucas correções, o número
  diz mais sobre quanto ela revisa do que sobre a IA.
- **Começa do zero.** Transações de antes da migração ficam de fora: para elas, só restaram as
  sugestões que ninguém corrigiu, e incluí-las inflaria o acerto.

## Stack

**Backend:** Python 3.12, FastAPI, SQLAlchemy 2, Pydantic, SQLite (dev) / PostgreSQL (Docker), pytest, Ruff
**Frontend:** React 19, TypeScript, Vite, Tailwind CSS, TanStack Query, Recharts
**IA:** Ollama (`qwen2.5:3b` por padrão) · Claude (opcional)
**Infra:** Docker multi-stage (um container serve a API e o frontend), Docker Compose, GitHub Actions,
migrações de banco com Alembic (aplicadas ao iniciar; bancos antigos são reconhecidos e atualizados sem perder dados)

## Rodando localmente

### Opção 1: Docker (mais simples)

Pré-requisito: [Docker Desktop](https://www.docker.com/products/docker-desktop/) (ou Docker + Compose no Linux).

```bash
docker compose up --build -d
```

Acesse http://localhost:8000 e crie a primeira conta. A documentação interativa da API fica em
http://localhost:8000/docs.

- Sobem dois containers: o **app** (API e frontend juntos) e o **PostgreSQL**. Os dados ficam em
  volumes (`pgdata` e `uploads`) e sobrevivem a `docker compose down` e a atualizações. Só
  `docker compose down -v` apaga os dados.
- **IA:** se o [Ollama](https://ollama.com/download) estiver instalado no computador, o app usa
  ele. Sem Ollama, a categorização segue com memória e regras. Para rodar o Ollama também dentro
  do Docker (baixa ~2 GB na primeira vez), crie um arquivo `.env` na raiz com
  `OLLAMA_BASE_URL=http://ollama:11434` e rode `docker compose --profile ollama up --build -d`.
  Isso exige memória: no Windows, o Docker roda numa máquina virtual com metade da RAM. Num
  notebook com 8 GB, só carregar o `qwen2.5:3b` levou **7 minutos dentro do Docker contra 14 s**
  no Ollama instalado direto no Windows, e a categorização passou do tempo limite. Por isso o
  padrão é usar o Ollama do computador; o Ollama no Docker vale para máquinas com 16 GB ou mais
  e para servidores Linux.
- **Reinício automático:** se o app cair, o Docker o reinicia, e as notas e transações que estavam
  na fila continuam de onde pararam.
- O app roda com um usuário sem privilégios dentro do container, e o banco não expõe porta para
  fora. Para trocar a senha do banco, defina `POSTGRES_PASSWORD` no `.env` antes do primeiro início.

### Opção 2: desenvolvimento

Pré-requisitos: Python 3.12+ e Node 20+. O [Ollama](https://ollama.com/download) é opcional.

```bash
# LLM local (opcional, mas recomendado)
ollama pull qwen2.5:3b

# Backend: http://localhost:8000
cd backend
python -m venv .venv
.venv/Scripts/activate        # Linux/macOS: source .venv/bin/activate
pip install -r requirements-dev.txt
uvicorn app.main:app --reload

# Frontend: http://localhost:5173 (em outro terminal)
cd frontend
npm install
npm run dev
```

Sem o Ollama instalado, o app funciona normalmente, só que sem a etapa de LLM. Para testar,
use o botão **"Usar dados de exemplo"** ou importe [`exemplos/extrato-nubank-exemplo.csv`](exemplos/extrato-nubank-exemplo.csv).

### Configuração

Variáveis de ambiente (ou `backend/.env`, veja [`backend/.env.example`](backend/.env.example)):

| Variável | Padrão | Descrição |
|---|---|---|
| `DATABASE_URL` | `sqlite:///./financas.db` | Qualquer URL do SQLAlchemy |
| `LLM_PROVIDER` | `ollama` | `ollama`, `anthropic` ou `none` |
| `OLLAMA_MODEL` | `qwen2.5:3b` | Qualquer modelo do Ollama com suporte a saída estruturada |
| `ANTHROPIC_API_KEY` | — | Só para `LLM_PROVIDER=anthropic` (serviço pago) |
| `UPLOAD_DIR` | `./data/uploads` | Onde ficam os XMLs e fotos enviados |
| `PHOTO_LLM_FALLBACK` | `false` | Reler por LLM cupons cuja soma não fecha (recomendado só com modelo rápido) |
| `COOKIE_SECURE` | `false` | Cookie de sessão só por HTTPS: ligue ao publicar o sistema com HTTPS |

## Testes

```bash
cd backend
pytest          # 277 testes: notas e cupons, planilha, itens, login, isolamento, migrações, IA
pytest --cov    # o mesmo, com a cobertura do código (88%; o CI falha abaixo de 85%)
ruff check .

cd frontend
npx playwright install chromium   # só na primeira vez
npm run test:e2e                  # teste end-to-end num navegador de verdade
```

O **teste end-to-end** (Playwright) abre o app num Chromium, cria a conta, envia um XML de nota
fiscal, carrega os dados de exemplo, confere o alerta do dashboard, faz um lançamento por texto,
confere as assinaturas (reajuste, cobrança atrasada e "Não é assinatura") e testa o erro de senha. Ele sobe
a API sozinho, com um banco novo numa pasta temporária ([`scripts/e2e_server.py`](backend/scripts/e2e_server.py)),
então nunca toca no banco de desenvolvimento. Logo na primeira execução, ele achou um falso
alarme que os testes de unidade tratavam como "esperado": **toda NF-e com desconto num item ia
para revisão**, porque a conta quantidade × unitário não considerava o desconto. No XML essa
conta é redundante (a SEFAZ já recusa nota em que ela não fecha), e agora só vale para fotos,
onde costuma indicar erro de OCR.

O CI roda lint, testes, o build do frontend e o teste end-to-end a cada push, e depois **sobe o
app no Docker** com PostgreSQL e faz um teste de fumaça: cria uma conta e envia uma nota. Foi
esse teste que faltou para pegar um erro de permissão na pasta de uploads, que só aparecia com o
container rodando.

## Estrutura

```
backend/app/
├── main.py                  # app FastAPI, CORS, frontend estático, rotas protegidas
├── auth.py                  # senhas (scrypt), sessões por cookie e HTTP Basic (Power BI)
├── tenancy.py               # isolamento: cada usuário só enxerga as próprias linhas
├── models.py / schemas.py   # SQLAlchemy e Pydantic
├── routers/                 # login, lançamentos, funcionários, extrato, dashboard, assistente, BI
└── services/
    ├── fiscal/
    │   ├── nfe_xml.py       # XML de NF-e/NFC-e (layout 4.00)
    │   ├── photo.py         # foto: QR Code + OCR
    │   ├── receipt_parser.py# leitor por padrões do DANFE NFC-e
    │   ├── keys.py          # chave de acesso e CNPJ (dígitos verificadores)
    │   ├── validation.py    # regras que decidem: confirmar ou revisar
    │   ├── items.py         # categorias dos itens (memória → regras → LLM)
    │   ├── processor.py     # fila em segundo plano: arquivo → lançamento
    │   └── export.py        # Excel (lançamentos, itens, categorias, reembolsos)
    ├── assistant.py         # ferramentas do assistente e prompt
    ├── importer.py          # parsers de CSV (Nubank, Inter, genérico) e OFX
    ├── ingest.py            # caso de uso: importar → deduplicar → categorizar
    ├── recurring.py         # assinaturas e contas fixas (regra fixa, sem LLM)
    ├── text.py              # normalização de descrições e chave do estabelecimento
    └── categorizer/
        ├── pipeline.py      # cascata memória → regras → LLM
        ├── rules.py         # regras de palavra-chave
        ├── defaults.py      # categorias e palavras-chave padrão
        └── llm.py           # provedores Ollama e Anthropic: categorização e tool use
backend/evals/               # conjuntos rotulados (desenvolvimento e teste) + avaliação
backend/scripts/             # reimportar a planilha da empresa; criar usuário / trocar senha
frontend/src/
├── pages/                   # Lançamentos, revisão, Funcionários, Extrato, Assinaturas, Assistente
└── components/ui.tsx
```

## Próximos passos

- [ ] Leitura do QR Code ao vivo pela câmera do celular (mais confiável que foto)
- [ ] Conciliação: ligar cada lançamento ao pagamento no extrato bancário
- [ ] Conjunto de fotos de cupons rotuladas para medir o leitor como já é medida a categorização
- [x] Avaliação automatizada do assistente (perguntas com respostas esperadas), como já existe para a categorização
- [x] Assistente: nome de loja usado como categoria ("Netflix") deve virar busca por estabelecimento
- [x] Assistente: frase "no último mês" em pergunta de 3 meses
- [x] Assistente: "quanto gastei por mês" deve usar a evolução mensal
- [x] Conjunto separado de perguntas de teste para o assistente (78% em 9 perguntas com `qwen2.5:3b`)
- [x] Assistente: comparar períodos ("gastei mais que no mês passado?"), o erro do conjunto de teste
- [x] Segundo conjunto rotulado, separado, só para teste (evita ajustar o prompt para a prova)
- [ ] Aumentar o conjunto de teste e pedir a outra pessoa para rotular parte dele
- [x] Comparar um modelo menor (`qwen2.5:1.5b`) com a mesma avaliação
- [ ] Comparar um modelo maior (7B), numa máquina com mais memória
- [x] Categoria "Cuidados pessoais" (barbearia, salão), medida antes e depois
- [x] Alertas de gastos fora do padrão no dashboard
- [x] Assinaturas e contas fixas encontradas no extrato, com reajustes e cobranças que não vieram
- [ ] Assinaturas anuais e duas assinaturas no mesmo estabelecimento
- [ ] Resumo mensal escrito pela IA, a partir dos alertas (com checagem de fatos)
- [x] Lançamento por texto livre ("gastei 45 no mercado ontem")
- [x] Métricas de acerto da IA em produção, a partir das correções do usuário
- [x] Login com múltiplos usuários, cada um com os próprios dados
- [ ] Compartilhar um organizador entre pessoas (ex.: sócios da mesma empresa)
- [x] Limite de tentativas de login e conta administradora
- [x] Guardar as tentativas de login no banco, para valer com vários processos do servidor
- [ ] Filas em segundo plano fora da memória (ex.: Redis + RQ), para rodar vários processos
