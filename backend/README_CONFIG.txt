O banco é SQLite: nenhum servidor precisa ser configurado.
O arquivo database/vitality_pet.sqlite é criado automaticamente na primeira execução.
Para recriar do zero: python init_db.py
Copie .env.example para .env e gere SECRET_KEY e FERNET_KEY (obrigatorio para os CPFs continuarem legiveis depois de reiniciar).
Login demonstrativo: admin@vitalitypet.com
A senha do administrador de demonstracao nao fica no repositorio. Troque-a antes de qualquer uso real.
A chave Fernet de exemplo está configurada para decifrar apenas os CPFs fictícios inseridos pelo SQL.
Troque as chaves antes de usar dados reais.
