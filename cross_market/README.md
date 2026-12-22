# Cross-Market Lab (ramo de desenvolvimento)

Isolado: não altera `main`, colectores, workflows de produção, motor de Backtest nem estratégias. Sem merge e sem publicação.

- `oddspapi_piloto.py`, `oddspapi_analise.py`, `piloto_jogos.json`, `piloto_catalogo.json`: piloto OddsPapi (só leitura; do workflow saem apenas agregados).
- `piloto_resultado.txt`: agregados da execução 51050955004, de 22/12/2026.
- `auditoria_temporal/`: scripts da auditoria corrigida, tal como correram. Ordem: `runs` → `logs` → `versoes` → `auditoria` → `elegivel`; `segunda_via` refaz a contagem sem código comum; `par`, `congelada`, `relogio` e `acerto` são verificações. Os caminhos `/home/claude/...` são os da sessão.
- Dados: ramo `cross-market-dados`. Jogos com início desde 23/12/2026 ficam reservados para o teste final e não se usam.
