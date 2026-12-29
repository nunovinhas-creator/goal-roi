# 0012 — Black Box: laboratório de investigação fora da produção

**Contexto.** O Nuno pediu uma procura sistemática de padrões nos movimentos das odds, com milhões de combinações e validação a sério. A
produção corre de 20 em 20 minutos só com a biblioteca padrão; este trabalho precisa de numpy, polars, LightGBM e de uma hora de cálculo.

**Decisão.**

- Tudo em `research/blackbox/`. Lê cópias dos ramos de dados e não escreve em nenhum. Nenhum workflow o corre e nada da produção o importa.
- Dependências próprias, em `research/blackbox/requirements.txt`. A produção continua sem nenhuma.
- No repositório ficam o código, os relatórios e os registos. As bases e as séries de odds não.
- A página `docs/blackbox.html` é uma fotografia: lê `docs/blackbox-dados.json`, que só tem resumos, e muda quando alguém corre o
  laboratório e abre uma PR.
- Cada experiência tem um identificador feito da configuração, do código e dos dados.

**Rejeitado.** Um workflow com a pesquisa agendada: repetir a procura nos mesmos jogos só gasta a amostra de teste. Juntar isto ao
Cross-Market Lab: esse tem um teste final a decorrer, com seis estratégias congeladas, e uma só leitura. O Black Box usa alguns
dos mesmos jogos com outras regras e não calcula nenhuma das seis.

**Consequências.** Um padrão que saia daqui só passa a teste em produção com regra pré-registada e jogos novos, como o padrão em foco.
