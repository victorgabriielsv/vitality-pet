# Vitality Pet — Sistema de Gestão Veterinária
Projeto em Python Flask + **SQLite**.

Sistema para pet shop: a equipe organiza o dia na loja e as visitas em casa, e o tutor agenda e acompanha o pet pelo celular.

## Como fica

**Hoje**: o dia da equipe, com o próximo atendimento, as rotas de quem vai até a casa dos tutores e o que já foi feito.

![Tela Hoje](docs/telas/hoje.png)

**Vitality em Casa**: as visitas de cada profissional, com endereço, deslocamento e fotos depois do atendimento.

![Tela Vitality em Casa](docs/telas/em-casa.png)

**Pets**: cada pet com a foto do último atendimento.

![Tela Pets](docs/telas/pets.png)

**Área do tutor**: entrar e acompanhar o pet pelo celular.

<p>
  <img src="docs/telas/tutor-entrar.png" alt="Entrar na área do tutor" width="62%">
  <img src="docs/telas/tutor-celular.png" alt="Área do tutor no celular" width="30%">
</p>

Os tutores, pets, telefones e endereços das telas são fictícios. As fotos dos pets são do [Unsplash](https://unsplash.com/license).

## Executar
1. Instale Python 3.10+ (o SQLite já vem junto com o Python — não precisa instalar servidor de banco).
2. Abra o terminal na pasta `backend/`.
3. Crie/ative o ambiente virtual: `python -m venv .venv` e `.venv\Scripts\activate` (Windows) ou `source .venv/bin/activate` (Linux/Mac).
4. Instale: `pip install -r requirements.txt`.
5. (Opcional) copie `.env.example` para `.env` para trocar as chaves.
6. Execute `python app.py` e acesse `http://127.0.0.1:5000`.

O arquivo `database/vitality_pet.sqlite` é criado automaticamente na primeira execução, a partir de `database/vitality_pet.sql`.
Na primeira execução ele já vem com a demonstração: 9 tutores, 11 pets com foto, histórico e o dia de hoje cheio, igual às telas acima. Para começar vazio, coloque `DEMO=0` no `.env`.
Para refazer a demonstração com as datas do dia (por exemplo, antes de apresentar), dê dois cliques em `preparar-demonstracao.bat`. As fotos ficam em `demo/fotos/`: troque um arquivo mantendo o nome para trocar a foto daquele pet.

**Para entrar:** equipe com `admin@vitalitypet.com` e senha `Admin@123`; área do tutor (`/tutor`) com `ana@email.com` e senha `Teste@123`. São contas de demonstração.
Para apagar tudo e recriar o banco com os dados demonstrativos: `python init_db.py` (dentro de `backend/`).
Também dá para abrir o banco no DB Browser for SQLite ou rodar `sqlite3 vitality_pet.sqlite < vitality_pet.sql`.

**Login:** o banco de exemplo cria um administrador de demonstração (admin@vitalitypet.com). Troque a senha dele antes de qualquer uso real.

## Entregas
- `docs/documentacao.pdf`
- `docs/der.png`
- `database/vitality_pet.sql`
- Código do login, dashboard, tutores, pets e agendamentos em `backend/`.

O sistema usa hash de senha, sessão com expiração configurável (30 minutos por padrão), CPF criptografado com Fernet e relacionamentos por chaves estrangeiras (`PRAGMA foreign_keys = ON`). Dados demonstrativos são fictícios. As chaves ficam no arquivo `backend/.env`, que não vai para o GitHub: copie `backend/.env.example` e gere as suas.

## Novidades (dezembro de 2026)
- **Serviços** (`/servicos`): preço, duração e onde é feito (loja, casa ou os dois).
- **Vitality em Casa** (`/casa`): agenda do dia por profissional; recusa visitas que batem, contando a duração do serviço e 30 min de deslocamento.
- **Ficha do pet** (`/pets/<id>`): histórico, observações e fotos depois de cada atendimento. As fotos ficam em `uploads/` (fora da pasta pública) e só a equipe e o tutor dono do pet conseguem ver.
- **Lembretes** (`/lembretes`): mensagens prontas para o WhatsApp (próximas 48 h, pets sem vir há mais de 30 dias e convite para o app). O botão só abre o WhatsApp; quem envia é a equipe.
- **Área do tutor** (`/tutor`): feita para o celular. No primeiro acesso o tutor usa o e-mail e o CPF do cadastro e cria uma senha. Depois agenda sozinho (só aparecem horários livres, de segunda a sábado, das 8h às 18h), cancela e vê o diário do pet com as fotos. Se esquecer a senha, a equipe clica em "Usa o app" na lista de Tutores para liberar um novo primeiro acesso.

Ao abrir, o sistema atualiza um banco antigo sozinho (só acrescenta tabelas e colunas). Cópias de segurança feitas antes de cada mudança: `database/vitality_pet.antes-*.sqlite`.

**Testes:** dentro de `backend/`, rode `python -m unittest discover -s tests -t .` (usam um banco temporário, nunca o real).

## Direitos autorais

© 2026 victorgabriielsv. Todos os direitos reservados.

O código está público para consulta. Não é permitido copiar, modificar, distribuir ou usar este sistema, no todo ou em parte, sem autorização por escrito do autor.
