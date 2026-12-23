# 0010 — Cross-Market Lab separado das recolhas e com regras congeladas

**Contexto.** O Lab estuda se os movimentos de uns mercados da Pinnacle antecipam os de outros no mesmo jogo, e se isso dá vantagem.
Precisa das odds que o `pinnapi-live` já recolhe. Não pode gastar pedidos, mexer nas estratégias existentes nem enviar avisos.

**Decisão.**

- Código próprio em `cross_market/`, só com a biblioteca padrão. Lê o estado publicado em `pinnapi-dados`. Não faz pedidos à rede.
- Workflow próprio, `cross-market-lab.yml`, sem segredos. Escreve só no ramo `cross-market-painel-dados`: `cross_market.json` (o que a
  página mostra) e `cross_market_registo.json` (os sinais do teste final). Se falhar, nenhum outro workflow pára.
- As seis estratégias, os pesos e os limiares estão em `cross_market/protocolo.json`. O SHA-256 está fixado nos testes e gravado no
  registo. Se o ficheiro mudar a meio do teste, a execução pára em vez de misturar regras.
- Três períodos sem sobreposição: treino (08 a 14/12/2026), validação (15 a 21/12, lida uma vez) e teste final (jogos desde 24/12, com o
  sinal gravado antes do início). O teste final tem uma só leitura: 300 sinais medidos em cada estratégia, ou 28/02/2027.
- A medida que decide é o CLV líquido, isto é, a odd apostada contra a probabilidade sem margem no fecho. O ROI não chega para validar.

**Resultado da validação.** CLV líquido entre −5,2 % e −5,6 % nas seis, com o intervalo a 95 % todo abaixo de zero. Apostar sem sinal dava
entre −5,6 % e −6,1 %. As seis ficaram rejeitadas. Duas tiveram ROI positivo (+8,8 % e +7,1 %), com intervalos que incluem prejuízo.

**Rejeitado.** Juntar o Lab ao `pinnapi-live` (uma falha aqui atrasava os alertas); usar as séries em bruto da OddsPapi em ramos
públicos; afinar as regras depois de ver a validação.

**Consequências.** Uma regra nova exige um protocolo novo e jogos que ainda não tenham sido usados. A 22/12/2026 a recolha passou a
gravar quando uma linha é retirada, e o motor deixa de a considerar disponível a partir daí. Isso não altera nenhum número do treino ou da
validação, que são anteriores.
