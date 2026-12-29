# goal-roi

Recolhe odds da Pinnacle de 20 em 20 minutos, liquida os jogos e mede, com apostas simuladas e regras fixadas antes, se algum movimento de
odds dá vantagem. Não aposta dinheiro.

**Site:** https://nunovinhas-creator.github.io/goal-roi/

**Nada está validado.** Rentabilidade não demonstrada. O que se provou que não dava lucro foi retirado a 28/12/2026
([ADR 0011](docs/adr/0011-limpeza-2026-12-28.md)).

- O que corre, o que está em teste e onde estão os dados: [`docs/architecture.md`](docs/architecture.md)
- Porque é assim: [`docs/adr/`](docs/adr/README.md)
- Segredos e variáveis: [`docs/environment.md`](docs/environment.md)
- Quando algo pára: [`docs/runbooks.md`](docs/runbooks.md)
- Laboratório de investigação, fora da produção: [`research/blackbox/`](research/blackbox/README.md)

## Alerta do Telegram

Há um só: **«Under 2,5 a cair → Mais de 2,5»**. Sai 15 a 90 minutos antes do início, uma vez por jogo, quando o Under 2,5 da Pinnacle caiu
12 % ou mais em 24 horas. Está em teste.

## Mexer no código

```bash
pip install -r requirements-dev.txt        # só o ruff; a produção não tem dependências
ruff check scripts cross_market tests
python3 -m unittest discover -s tests
node --test tests/backtest-core.test.cjs
```

- Uma regra em teste não se ajusta a meio. Mudar um limiar é um teste novo, com jogos novos.
- Mudar `pinnacle_drops.py`, `pinnacle_delta.py`, `oddspapi_recolha.py` ou `estado_partes.py` obriga a actualizar o SHA-256 em
  `.github/workflows/oddspapi-recolha.yml`, na mesma PR (há um teste).
- `cross_market/protocolo.json` está congelado até ao fim do teste final.
- Os ramos de dados não têm histórico: nunca se apagam à mão.

## Arquivo

O projeto completo antes da limpeza, com os sinais do bot, os dados e as auditorias, está no ramo `arquivo/antes-da-limpeza-2026-12-28`.
