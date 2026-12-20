# Requisitos — Vitality Pet
## Funcionais
RF01 Login por e-mail/senha; RF02 validar falha de autenticação; RF03 mostrar nome do usuário; RF04 navegação entre módulos e logout; RF05 cadastrar/pesquisar/editar tutor; RF06 CPF criptografado; RF07 cadastrar pet associado a tutor; RF08 listar agendamentos por data/hora; RF09 exibir tutor e pet; RF10 atualizar data/hora.
## Não funcionais
RNF01 aplicação web responsiva; RNF02 senhas armazenadas como hash; RNF03 sessão expira após tempo configurável; RNF04 PK/FK no banco; RNF05 CPF cifrado antes da persistência.
## Regras
Todo pet e agendamento deve referenciar tutor existente; agendamentos em ordem cronológica; pelo menos três registros por tabela.
