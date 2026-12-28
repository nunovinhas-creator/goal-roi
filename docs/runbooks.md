# Runbooks de recuperação

Procedimentos para as avarias que não se resolvem sozinhas. Regra geral: **nenhum destes casos se resolve apagando ou recriando
ficheiros de estado**. Os estados vivem nos ramos de dados (`pinnapi-dados`, `pinnacle-dados`, `cross-market-painel-dados`), que só têm um
commit: apagar é perder.

---

## 1. Publicação bloqueada

**Sintoma.** `pinnapi-live` ou `pinnacle-drops` fica a vermelho no passo de publicação, com «Publicação bloqueada» e o
motivo. O novo estado perdia jogos já publicados, ou o arquivo de fechos encolhia. O ramo fica com a última versão boa.

**Efeito.** Perde-se essa ronda. No `pinnapi-live`, se o bloqueio for na primeira publicação, os avisos dessa ronda não
são enviados. A ronda seguinte arranca na mesma e parte da versão boa.

**Recuperar.** Um caso isolado não pede nada. Se se repetir, ver no registo o passo «Estado anterior» (o ficheiro lido do
ramo chegou vazio ou cortado?) e a última alteração a `load_state` ou a `STATE_VERSION`.

**Não fazer.** Retirar a verificação para desbloquear: o ramo não tem histórico e a versão boa seria apagada. Uma poda
de jogos feita de propósito altera a regra em `scripts/estado_partes.py` (`verificar`), na mesma PR.

**«O GitHub recusa a partir de 100».** Um ficheiro passou os 95 MiB. Os estados e o arquivo de fechos passam sozinhos a partes aos
80 MiB, por isso só acontece com `ESTADO_FORMATO=inteiro` (Settings → Secrets and variables → Actions → Variables): apagar a
variável e correr o workflow outra vez. Se for uma parte (`topo/…`), é preciso dividi-la no código.

**«Estado ilegível».** Falta uma parte no ramo, ou uma parte não tem o SHA-256 do índice. A execução pára antes de gastar pedidos.
O GitHub guarda durante algum tempo os commits substituídos: o SHA anterior está no registo da última publicação boa
(«publicado RAMO SHA»).

**Voltar ao formato anterior.** `ESTADO_FORMATO=duplo` ou `inteiro`: a publicação seguinte refaz o ficheiro inteiro a partir das partes.
`inteiro` só é possível enquanto ele tiver menos de 95 MiB, e `duplo` enquanto tiver menos de 80 ([ADR 0009](adr/0009-estados-em-partes.md)).

---

## 2. Recolha OddsPapi por juntar

**Sintoma.** `pinnacle-drops` a vermelho com «por juntar», ou `oddspapi-recolha` a vermelho com «recolha por juntar».

**Efeito.** A liquidação continua. A recolha seguinte não faz pedidos enquanto a anterior não estiver junta (24 h).

**Recuperar.** Correr o `pinnacle-drops` à mão: volta a tentar todas as entregas das últimas 160 h. Se o artefacto tiver
sido apagado, a recolha volta a arrancar sozinha ao fim de 24 h e pede outra vez esses dias.

**«A conta da OddsPapi não foi lida e nada foi recolhido».** A OddsPapi não respondeu à consulta da conta ou recusou a chave,
e não houve nenhum dia, jogo ou resultado para entregar. Ver no registo a linha «conta OddsPapi»: com 401 ou 403,
trocar a chave no ambiente `oddspapi`; com outro erro, a recolha seguinte tenta outra vez. Se só a consulta falhar e houver dias
recolhidos, a execução fica verde com um aviso e a entrega segue. Quota gasta com a conta lida é normal e fica verde.

**«Código verificado» a vermelho.** Um dos quatro ficheiros mudou sem o hash. Se não foi uma PR tua, tratar como
alteração não autorizada: ver o último commit desse ficheiro antes de atualizar o hash.

---

## 3. Cross-Market Lab parado

**Sintoma.** A página do Lab diz «Atrasado», ou `cross-market-lab` está a vermelho.

**Efeito.** Só no Lab. As recolhas, os alertas e as outras páginas não dependem dele.

**Recuperar.** Correr o `cross-market-lab` à mão. Depois de uma pausa, lê versões intermédias que a recolha publicou (até 12, de 2,5 em
2,5 h) para não perder jogos. Os que ainda assim faltarem contam como perdidos e aparecem no separador Sinais.

**«O protocolo mudou a meio do teste».** `cross_market/protocolo.json` não é o que está no registo. Repor o ficheiro. Se a mudança for
de propósito, é um teste novo: outro protocolo, outro registo e jogos ainda não usados.

---

## 4. A recolha parou

**Sintoma.** A página inicial mostra uma última recolha com mais de uma hora.

**Efeito.** Sem odds novas não há apostas simuladas nem alerta. Os jogos que passaram entretanto perdem-se: a pinnapi não dá histórico.

**Recuperar.** Correr o `pinnapi-live` à mão (Actions → Run workflow). Cada execução pede a seguinte; se a cadeia se partir, o agendamento
de reserva volta a pegar-lhe. Se falhar logo, ver no registo o passo «Fotografia das odds»: «HTTP 401» ou «403» é a chave `PINNAPI_KEY`;
«limite diário atingido» resolve-se sozinho à meia-noite UTC.
