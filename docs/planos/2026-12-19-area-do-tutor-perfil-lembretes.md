# Área do tutor, perfil do pet e lembretes — Plano

> Executado direto nesta sessão (o usuário autorizou seguir sozinho e ver só o resultado). Testes com `unittest` antes do código.

**Objetivo:** fechar o passo 1 do roteiro: o tutor agenda sozinho pelo celular, cada pet tem perfil com histórico e fotos pós-atendimento, e a equipe tem lembretes prontos para mandar no WhatsApp.

## Decisões

- **Banco (aditivo, via `migrar`)**: `tutores.senha_hash`, `tutores.endereco`; `agendamentos.origem` (`equipe` ou `tutor`); tabela `acompanhamentos(id, agendamento_id, observacao, foto, criado_em)`. Backup do banco antes: `database/vitality_pet.antes-tutor-*.sqlite`.
- **Entrada do tutor**: `/tutor/entrar` com e-mail e senha. Primeiro acesso confere e-mail + CPF (o CPF cifrado é decifrado para comparar) e cria a senha (mínimo 8 caracteres, guardada como hash). Sessão do tutor (`tutor_id`) separada da equipe (`user_id`): um não entra nas telas do outro.
- **Horários livres** (`regras.py`): funcionamento de segunda a sábado, 08:00 às 18:00, de 30 em 30 min; o atendimento precisa terminar até as 18:00; horário passado não aparece.
  - Loja: livre se não houver outro atendimento na loja a menos de 30 min (mesma regra do aviso que a Agenda já usa).
  - Casa: livre se algum profissional que atende em casa estiver sem conflito (duração + 30 min de deslocamento); o sistema escolhe o primeiro livre.
  - O servidor confere de novo ao salvar, então dois tutores no mesmo horário não passam.
- **Fotos**: só JPG, PNG ou WebP (confere a assinatura do arquivo, não só a extensão), até 6 MB, nome aleatório, guardadas em `sistema/uploads/` fora da pasta pública; servidas por `/fotos/<nome>` só para a equipe ou para o tutor dono do pet.
- **Lembretes**: tela `/lembretes` com (a) atendimentos das próximas 48 h e (b) pets sem visita concluída há mais de 30 dias. Cada linha tem um botão que abre o WhatsApp com a mensagem pronta (`wa.me`). O sistema não envia nada sozinho.
- **Sem dependência nova.** Flask, Jinja, CSS e JS puros.

## Tarefas

1. Migração + regras de horários livres (testes de `horarios_loja`, `horarios_casa`, domingo fechado, fim às 18h, passado some).
2. Perfil do pet para a equipe (`/pets/<id>`): dados, números, histórico com acompanhamentos, formulário de observação + foto; fotos protegidas.
3. Área do tutor (`/tutor/...`): entrar, primeiro acesso, início (próximos e pets), agendar em passos com horários livres (`/tutor/api/horarios`), cancelar o próprio agendamento futuro, perfil do pet só leitura com fotos.
4. Lembretes (`/lembretes`) + item no menu; endereço do tutor no cadastro e preenchido sozinho no pedido em casa.
5. Verificação: suíte inteira, navegador no PC e celular numa cópia do banco, banco real conferido.

## Pontos de atenção

1. Tutor A tentando ver pet, foto ou cancelar agendamento do tutor B: recusado.
2. Dois pedidos no mesmo horário: o segundo é recusado com mensagem clara.
3. Arquivo que não é imagem renomeado para `.jpg`: recusado.
4. Tutor sem e-mail cadastrado: não consegue primeiro acesso, mensagem pede para falar com a loja.
5. Telefone sem DDD ou vazio: o lembrete aparece sem botão de WhatsApp, com aviso.
