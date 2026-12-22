# ADR 0005: a chave OddsPapi e a escrita no repositório em workflows diferentes

**Contexto.** O `pinnacle-drops.yml` recebia a chave OddsPapi e tinha `contents: write` no mesmo trabalho. O repositório é
público. Quem consegue escrever num repositório consegue ler os segredos do repositório a partir de qualquer ramo.

**Decisão.**

1. `oddspapi-recolha.yml` recebe a chave e não escreve no repositório. Entrega só as diferenças, num artefacto de 7 dias.
2. `pinnacle-drops.yml` escreve e nunca recebe a chave. Junta as entregas por publicar, liquida e publica.
3. A chave é um segredo do ambiente `oddspapi`, limitado ao ramo `main`. Um ramo novo não a consegue ler.
4. Só corre ao lado da chave código com o SHA-256 fixado no próprio workflow, copiado para uma pasta limpa. Os outros
   workflows com `contents: write` podiam mudar um script no `main`, mas o `GITHUB_TOKEN` não pode mudar workflows.

**Consequências.** Mudar `pinnacle_drops.py`, `pinnacle_delta.py`, `oddspapi_recolha.py` ou `estado_partes.py` obriga a mudar o hash na mesma PR
(`tests/test_oddspapi_separada.py` falha se faltar). Uma publicação falhada já não perde a recolha. Quem pode mudar
workflows no `main` continua a poder chegar à chave: nenhuma separação dentro do repositório evita isso.
