# Registos de decisão de arquitetura (ADR)

Cada ficheiro regista uma decisão de fundo: o contexto, o que se decidiu, a alternativa rejeitada e o que isso implica.
Uma decisão nova que mude uma destas leva um ADR novo que a substitui (o antigo fica, marcado como substituído).

| N.º | Decisão | Estado |
|---|---|---|
| [0001](0001-fixed-rules-fail-closed.md) | Regras fixas, falhar fechado, registos só acrescentam | em vigor |
| [0002](0002-data-branches-orphan-lease.md) | Ramos de dados com um commit, publicados com `--force-with-lease` | em vigor (15/12/2026) |
| [0003](0003-publish-before-notify.md) | Publicar o estado antes de enviar avisos | em vigor |
| [0004](0004-pinnapi-two-phase-telegram.md) | `pinnapi-live`: reservar, publicar, enviar, publicar | em vigor (15/12/2026) |
| [0005](0005-single-settlement-rule.md) | Uma só regra de liquidação (`parser.payoff`) | em vigor (15/12/2026) |
| [0006](0006-rfc3161-receipts.md) | Recibos RFC 3161: a hora vem só da parte assinada | em vigor (15/12/2026) |
| [0007](0007-brain-memory.md) | Memória do cérebro por impressão digital do conteúdo | em vigor (15–16/12/2026) |
| [0008](0008-report-contract.md) | Contrato versionado do `report.json` | em vigor (15/12/2026) |
| [0009](0009-estados-em-partes.md) | Estados e arquivo de fechos em partes por dia, por causa do limite de 100 MiB | em vigor (23/12/2026) |
| [0010](0010-cross-market-lab.md) | Cross-Market Lab separado das recolhas e com regras congeladas | em vigor (23/12/2026) |
