@echo off
rem Enche o sistema com os dados da demonstracao (datas a partir de hoje).
rem Rode no dia da apresentacao. Antes de mexer, ele guarda uma copia do banco em database\.
cd /d "%~dp0backend"
python popular_demo.py
pause
