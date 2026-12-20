# Serviços e Vitality em Casa — Plano de implementação

> **Para quem executar:** siga tarefa por tarefa. Passos com `- [ ]`.

**Objetivo:** transformar os itens "Chegando" do menu (Serviços e Vitality em Casa) em telas que funcionam de verdade, com banco, rotas e o mesmo visual do resto do sistema.

**Arquitetura:** duas tabelas novas (`servicos`, `profissionais`) e quatro colunas novas em `agendamentos` (`servico_id`, `modalidade`, `profissional_id`, `endereco`). Uma agenda só, com modalidade `loja` ou `casa`, em vez de uma tabela separada para visitas: assim "Hoje", "Agenda" e "Vitality em Casa" leem a mesma fonte. Um banco que já existe ganha as tabelas e colunas novas sozinho na subida do app (`migrar(db_path)`), sem perder dados.

**Tecnologia:** Flask 3, SQLite, Jinja, CSS/JS puros (sem dependência nova). Testes com `unittest` da biblioteca padrão e o `test_client` do Flask, sempre num banco temporário.

## Regras gerais

- Não mexer em `_base\` nem no banco real `database\vitality_pet.sqlite` durante os testes: cada teste usa um arquivo temporário via `DATABASE_PATH`.
- Visual herdado: Figtree, azul `#2B44C9`, cores `--loja*` (verde) e `--casa*` (amarelo) que já estão em `style.css`, plaquinhas, selos e painel "carteirinha" à direita.
- Textos em português, sem jargão.
- Sem push, sem PR. A pasta não é repositório git, então não há commits.

## Modelo de dados

```sql
CREATE TABLE servicos (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  nome VARCHAR(100) NOT NULL,
  descricao VARCHAR(400),
  preco REAL NOT NULL CHECK (preco >= 0),
  duracao_min INTEGER NOT NULL DEFAULT 60 CHECK (duracao_min > 0),
  modalidade VARCHAR(10) NOT NULL DEFAULT 'ambos' CHECK (modalidade IN ('loja','casa','ambos')),
  ativo INTEGER NOT NULL DEFAULT 1 CHECK (ativo IN (0,1)),
  criado_em DATETIME DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE profissionais (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  nome VARCHAR(120) NOT NULL,
  telefone VARCHAR(25),
  atende_casa INTEGER NOT NULL DEFAULT 1 CHECK (atende_casa IN (0,1)),
  ativo INTEGER NOT NULL DEFAULT 1 CHECK (ativo IN (0,1)),
  criado_em DATETIME DEFAULT CURRENT_TIMESTAMP
);
-- agendamentos ganha:
servico_id INTEGER REFERENCES servicos(id)
modalidade VARCHAR(10) NOT NULL DEFAULT 'loja' CHECK (modalidade IN ('loja','casa'))
profissional_id INTEGER REFERENCES profissionais(id)
endereco VARCHAR(240)
```

Dados de exemplo (pelo menos três por tabela): Banho e tosa R$ 80 / 90 min / ambos; Consulta de rotina R$ 150 / 30 min / loja; Vacina V10 R$ 120 / 20 min / ambos; Corte de unhas R$ 35 / 20 min / ambos. Profissionais: Júlia Andrade, Pedro Rocha, Camila Torres.

## Regras de negócio

- Visita em casa exige: serviço que aceite casa (`casa` ou `ambos`), profissional ativo com `atende_casa=1`, endereço preenchido e data/hora.
- Conflito do profissional: duas visitas do mesmo profissional não podem se sobrepor. A janela de cada visita é `[início, início + duração do serviço + 30 min de deslocamento)`. Visitas canceladas não contam. Se houver conflito, o pedido é recusado com uma mensagem que diz com quem e a que horas.
- Serviço com agendamentos não é apagado: é desativado (`ativo=0`) e some das listas de escolha, mas continua no histórico.
- Preço é guardado em reais (REAL) e mostrado como `R$ 80,00`.

## Arquivos

- Modificar `database/vitality_pet.sql`: tabelas, colunas e dados de exemplo novos (banco novo).
- Modificar `backend/db.py`: `migrar(db_path: str) -> None`, idempotente, cria o que faltar num banco antigo.
- Criar `backend/regras.py`: funções puras de regra (`conflito_profissional`, `brl`), testáveis sem Flask.
- Modificar `backend/app.py`: rotas de Serviços e de Vitality em Casa; agenda passa a mostrar modalidade e serviço.
- Criar `backend/templates/servicos.html` e `backend/templates/casa.html`.
- Modificar `backend/templates/base.html` (menu: tirar "Chegando"), `agendamentos.html` e `dashboard.html` (selo loja/casa, texto "Em breve" sai).
- Modificar `backend/static/css/style.css` e `backend/static/js/app.js`.
- Criar `backend/tests/test_servicos_casa.py`.

## Pontos de atenção na revisão

1. Banco antigo (o atual, sem as colunas novas) abre sem erro e mantém tutores, pets e agendamentos.
2. Visita marcada exatamente no fim da janela de outra (início + duração + 30) é aceita; um minuto antes é recusada.
3. Preço com vírgula digitado pelo usuário ("80,50") é aceito; preço negativo ou vazio é recusado com mensagem.
4. Serviço só de loja não aparece na escolha de Vitality em Casa, e o servidor recusa se alguém forçar pelo formulário.
5. Agendamentos antigos sem serviço continuam aparecendo na Agenda (como "Na loja", motivo livre).

---

### Tarefa 1: Banco e migração

**Arquivos:** `database/vitality_pet.sql`, `backend/db.py`, `backend/app.py` (chamar `migrar` depois de `init_db`), `backend/tests/test_servicos_casa.py`

**Interfaces:** produz `migrar(db_path: str) -> None`; tabelas e colunas do modelo acima.

- [ ] Teste `test_migra_banco_antigo`: cria um banco com o SQL antigo (copiar de `_base`), roda `migrar`, confere que `servicos` e `profissionais` existem, que `agendamentos` tem as quatro colunas, que os 3 agendamentos antigos continuam lá com `modalidade='loja'`, e que rodar `migrar` duas vezes não dá erro.
- [ ] Rodar `python -m unittest tests.test_servicos_casa -v` dentro de `backend` e ver falhar.
- [ ] Implementar: `migrar` usa `CREATE TABLE IF NOT EXISTS`, lê `PRAGMA table_info(agendamentos)` e faz `ALTER TABLE ... ADD COLUMN` só do que falta; insere os serviços e profissionais de exemplo só se as tabelas estiverem vazias. Atualizar `vitality_pet.sql` com o mesmo esquema e exemplos.
- [ ] Rodar de novo e ver passar.

### Tarefa 2: Serviços

**Arquivos:** `backend/regras.py`, `backend/app.py`, `templates/servicos.html`, `base.html`, CSS, testes

**Interfaces:** produz `brl(valor: float) -> str` ("R$ 80,00"), `ler_preco(texto: str) -> float` (aceita "80", "80,5", "80.50"; `ValueError` se vazio ou negativo); rotas `GET/POST /servicos` (endpoint `servicos`), `POST /servicos/<id>/editar`, `POST /servicos/<id>/ativo` (liga/desliga).

- [ ] Testes: `test_brl`, `test_ler_preco` (inclui "80,50" → 80.5 e "-1" → ValueError); `test_cria_servico` (POST logado cria e aparece no GET com "R$ 80,00"); `test_servico_preco_invalido` (POST com preço vazio mostra mensagem e não grava); `test_desativa_servico`.
- [ ] Ver falhar, implementar, ver passar.
- [ ] Tela: lista em cartões agrupada por modalidade com selo "Na loja", "Em casa" ou "Loja e casa", preço e duração; painel azul à direita com o formulário de novo serviço e, ao clicar num serviço, a ficha para editar (mesmo padrão de troca da Agenda). Menu: "Serviços" vira link ativo.

### Tarefa 3: Vitality em Casa

**Arquivos:** `backend/regras.py`, `backend/app.py`, `templates/casa.html`, `base.html`, CSS, JS, testes

**Interfaces:** consome `servicos`, `profissionais`, `brl`. Produz `conflito_profissional(visitas: list[dict], inicio: datetime, duracao_min: int, ignorar_id: int | None = None) -> dict | None` (cada visita com `id`, `inicio`, `duracao_min`, `pet`; devolve a visita que conflita ou `None`; deslocamento fixo `DESLOCAMENTO_MIN = 30`). Rotas `GET/POST /casa` (endpoint `casa`), `POST /casa/<id>/status` (Concluído/Cancelado), `GET/POST /profissionais` (cadastro simples dentro da própria tela de Casa).

- [ ] Testes: `test_conflito_sobreposto` (visita 09:00 de 60 min; nova às 10:00 conflita, às 10:30 não); `test_conflito_ignora_cancelado`; `test_pede_visita` (POST com serviço `ambos`, profissional, endereço e horário cria agendamento `modalidade='casa'`); `test_recusa_sem_endereco`; `test_recusa_servico_so_loja`; `test_recusa_conflito` (mensagem cita o pet e o horário da outra visita).
- [ ] Ver falhar, implementar, ver passar.
- [ ] Tela: à esquerda, a agenda do dia por profissional (uma coluna por profissional, cartões amarelos "casa" com horário, pet, serviço e bairro/endereço), seletor de dia com setas; à direita, painel azul "Pedir visita": tutor → pet (reaproveita o filtro que já existe), serviço (só os que vão a casa, com preço), profissional, dia e horário, endereço. O aviso de conflito aparece no painel antes de enviar (JS), e o servidor confere de novo.

### Tarefa 4: Agenda e Hoje conversam com as novidades

**Arquivos:** `agendamentos.html`, `dashboard.html`, `app.py`, CSS, testes

- [ ] Testes: `test_agenda_mostra_modalidade` (agendamento casa aparece com selo "Em casa" e o nome do serviço); `test_agenda_antiga_sem_servico` (agendamento sem `servico_id` aparece normal).
- [ ] Novo agendamento na Agenda ganha campo opcional "Serviço" (só os de loja/ambos); o motivo continua livre.
- [ ] Hoje: contador "visitas em casa" e o texto "Em breve" do pilar Comodidade vira um link para Vitality em Casa.
- [ ] Ver passar.

### Tarefa 5: Verificação final

- [ ] Rodar toda a suíte de testes.
- [ ] Copiar `vitality_pet.sqlite` para a pasta temporária, subir o app apontando `DATABASE_PATH` para a cópia e conferir no navegador: criar serviço, pedir visita, provocar conflito, concluir visita; desktop e celular (375 px). Tirar capturas para `capturas/`.
- [ ] Conferir que o banco real não mudou (data de modificação e contagem de linhas iguais às de antes).
