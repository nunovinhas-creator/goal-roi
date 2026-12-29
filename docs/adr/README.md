# Registos de decisão de arquitetura (ADR)

Cada ficheiro regista uma decisão de fundo: o contexto, o que se decidiu, a alternativa rejeitada e o que isso implica.
Uma decisão nova que mude uma destas leva um ADR novo que a substitui (o antigo fica, marcado como substituído).

| N.º | Decisão | Estado |
|---|---|---|
| [0001](0001-fixed-rules-fail-closed.md) | Regras fixas, falhar fechado, registos só acrescentam | em vigor |
| [0002](0002-data-branches-orphan-lease.md) | Ramos de dados com um commit, publicados com `--force-with-lease` | em vigor (15/12/2026) |
| [0004](0004-pinnapi-two-phase-telegram.md) | `pinnapi-live`: reservar, publicar, enviar, publicar | em vigor (15/12/2026) |
| [0005](0005-oddspapi-recolha-separada.md) | Chave OddsPapi e escrita no repositório em workflows diferentes | em vigor (22/12/2026) |
| [0009](0009-estados-em-partes.md) | Estados e arquivo de fechos em partes por dia, por causa do limite de 100 MiB | em vigor (23/12/2026) |
| [0010](0010-cross-market-lab.md) | Cross-Market Lab separado das recolhas e com regras congeladas | em vigor (23/12/2026) |
| [0011](0011-limpeza-2026-12-28.md) | Limpeza: fica o que está em teste e o que o suporta | em vigor (28/12/2026) |
| [0012](0012-blackbox.md) | Black Box: laboratório de investigação fora da produção | em vigor (29/12/2026) |
| [0013](0013-previsoes-do-dia.md) | Previsões do dia: a Pinnacle prevê, o perfil explica, uma mensagem por manhã | proposto (29/12/2026) |
| [0014](0014-odd-mais-alta.md) | Melhorar a previsão: a IA não bate a Pinnacle, a odd mais alta entre casas ajuda | proposto (29/12/2026) |

Os números em falta (0003, 0006, 0007 e 0008) descreviam código retirado a 28/12/2026; estão no ramo de arquivo.
