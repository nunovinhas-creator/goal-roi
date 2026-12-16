# 0006 — Recibos RFC 3161: a hora vem só da parte assinada

**Contexto.** As certificações provam que uma escolha foi feita antes dos resultados com recibos de carimbo temporal
(FreeTSA). A hora era lida do texto completo da resposta, que inclui uma mensagem de estado não assinada: um recibo
verdadeiro podia ser apresentado com uma data anterior (achado S1, crítico).

**Decisão.** Extrair o token assinado (`TSTInfo`), ler dele a hora, o número de série e o algoritmo (cada um exatamente
uma vez) e verificar a assinatura sobre esse mesmo token. A raiz FreeTSA está fixada por impressão digital.

**Consequências.** `tests/test_temporal_audit.py` inclui uma resposta forjada e outros recibos hostis (assinatura
alterada, truncado, outro domínio, raiz não confiável), todos recusados.
