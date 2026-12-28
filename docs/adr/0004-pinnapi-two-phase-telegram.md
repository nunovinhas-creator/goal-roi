# 0004 — `pinnapi-live`: reservar, publicar, enviar, publicar

**Contexto.** O `pinnapi-live` (na altura, com os alertas do cérebro e do Over provável) escolhia, enviava e só depois publicava o estado em
`pinnapi-dados`. Uma queda entre o envio e a publicação repetia avisos (achado D9). O passo da recolha também tinha o
token do bot sem precisar dele (D2).

**Decisão.** Duas fases separadas por uma publicação:
1. `--claim-only` (sem token): decide e guarda os textos numa caixa de saída no estado, marcados com `RUN_ID`;
2. publicação (lease, [0002](0002-data-branches-orphan-lease.md));
3. `--send-outbox` (único passo com `TG_BOT_TOKEN`): envia só as reservas desta execução e grava o resultado real;
4. nova publicação.

Reservas de outra execução ficam `incerta` e nunca são reenviadas. Um envio recusado («falhou») tenta-se outra vez na execução seguinte,
enquanto o jogo não começar.

**Consequências.** *No máximo uma vez*: numa queda rara um aviso pode perder-se, mas nunca sai duas vezes. Confirmado em produção a
15/12/2026 (caixa de saída vazia depois de cada execução).
