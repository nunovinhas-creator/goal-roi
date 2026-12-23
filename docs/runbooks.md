# Runbooks de recuperação

Procedimentos para as avarias que param o sistema sem se resolverem sozinhas. Regra geral: **nenhum destes casos se
resolve apagando ou recriando ficheiros de estado** — isso pode repetir avisos já enviados ou apagar histórico. Os
ficheiros de `data/` estão no git; a recuperação faz-se a partir do histórico.

Antes de qualquer passo:

```bash
git pull --ff-only            # trabalhar sobre a versão publicada
python3 -m pytest -q tests/test_registry_integrity.py tests/test_stake_alerts.py   # o código está são
```

Depois de corrigir: commit com a explicação, push, e acompanhar a execução seguinte do workflow `collect`.

---

## 1. `hypotheses.json` corrompido (`RegistryError`)

**Sintoma.** O job falha com `brain.RegistryError: data/hypotheses.json: corrupt JSON …` (ou `unreadable`, ou
`expected a JSON object`). Desde o PR #207 o sistema pára em vez de tratar o registo como vazio e reescrevê-lo.

**Não fazer.** Apagar o ficheiro ou substituí-lo por `{}`: o registo seria recriado só com hipóteses novas, com datas
de nascimento novas, e a auditoria de cronologia (`decision_audit_provenance`, `llm_eval.registry_history`) deixaria de
bater certo.

**Recuperar.**

```bash
# versões recentes do registo
git log --format='%h %cI %s' -n 20 -- data/hypotheses.json
# a mais recente que carrega sem erro
for sha in $(git log --format=%h -n 20 -- data/hypotheses.json); do
  git show "$sha:data/hypotheses.json" > /tmp/h.json
  python3 -c "from pathlib import Path; from scangoal import brain; print('$sha', len(brain.load_registry(Path('/tmp/h.json'))))" && break
done
cp /tmp/h.json data/hypotheses.json
git add data/hypotheses.json && git commit -m "data: repor hypotheses.json a partir de <sha> (ficheiro corrompido)"
```

O registo só cresce: a versão reposta é um prefixo do que existia. As hipóteses nascidas depois dessa versão
perdem-se e, se o gerador as voltar a propor, nascem com data nova (correto para a cronologia).

Os mesmos passos servem para `data/llm_state.json` (`RegistryError` com esse caminho).

---

## 2. Canal Stake bloqueado (`StakeStateError`)

**Sintoma.** `STAKE_ALERTS_FAILED StakeStateError` no passo dos avisos, em todas as execuções. Ficheiros:
`data/stake_alerts_state.json` (estado) e `data/stake_alerts_log.jsonl` (registo append-only das intenções, a fonte
de verdade da deduplicação).

Ver a mensagem exata localmente:

```bash
python3 -c "
from pathlib import Path; from scangoal import stake_alerts as s
d = Path('data'); intents, _ = s.load_log(d / s.LOG_NAME); s.verify_state(s.load_state(d / s.STATE_NAME), intents); print('ok', len(intents))"
```

| Mensagem | Causa provável | O que fazer |
|---|---|---|
| `stake state and intent log disagree` | Queda entre a gravação do registo e a do estado (o registo fica uma intenção à frente). | Se o registo carrega sem erro e contém tudo o que o estado tem, reconstruir o estado a partir dele (abaixo). Se o estado tiver chaves que o registo não tem, o registo foi truncado: ver a linha seguinte. |
| `stake intent log missing, corrupt or truncated` | Registo apagado, editado ou cortado. | Repor do git a versão mais recente em que registo e estado concordam (mesmo procedimento do ponto 1, para os dois ficheiros, do **mesmo** commit). Nunca recriar o registo vazio. |
| `stake state missing or unreadable` / `invalid or truncated` | Estado apagado ou estragado. | Se o registo está são, reconstruir o estado a partir dele (abaixo). |
| `stake intent not confirmed on remote main` | O push da intenção falhou. A intenção já está gravada, por isso essa aposta nunca é enviada. | Ver o erro do push no log do workflow (proteção de ramo, conflito, token). Nada a reparar nos ficheiros. |
| `stake Telegram rejection confirmed` / `delivery failed or ambiguous` | O Telegram recusou ou não respondeu. A aposta não é reenviada. | Verificar o bot e o chat (`TG_BOT_TOKEN`, `TG_CHAT_ID`). Os ficheiros estão corretos. |
| `Stake alerts require NOTIFY_DURABLE=git on main` | Execução fora de `main` ou sem a barreira git. | Configuração do workflow; nada a reparar nos ficheiros. |

Reconstruir o estado a partir do registo (só quando o registo carrega sem erro):

```bash
python3 -c "
import json; from pathlib import Path; from scangoal import stake_alerts as s
d = Path('data'); intents, _ = s.load_log(d / s.LOG_NAME)
state = {'format': s.STATE_FORMAT, 'sent': intents, 'sent_total': len(intents)}
(d / s.STATE_NAME).write_text(json.dumps(state, indent=1, ensure_ascii=False, sort_keys=True) + '\n', encoding='utf-8')
print('estado reconstruído:', len(intents), 'intenções')"
git add data/stake_alerts_state.json && git commit -m "data: reconstruir stake_alerts_state a partir do registo"
```

Como o registo é a fonte da deduplicação, reconstruir o estado a partir dele nunca reenvia uma aposta.

---

## 3. `NOTIFY_STATE_MISSING` (ou `StateRegressed`)

**Sintoma.** O passo dos avisos imprime `NOTIFY_STATE_MISSING` ou falha com `StateRegressed`. O notificador recusa
tratar um estado ausente, vazio ou sem histórico como instalação nova, porque isso repetiria avisos antigos.

**Não fazer.** `python -m scangoal.notify --init-state` numa instalação que já enviou avisos. O comando recusa se
existir registo de entregas (`data/notify_log.jsonl`), e é esse o comportamento certo.

**Recuperar.**

```bash
git log --format='%h %cI %s' -n 10 -- data/notify_state.json
git show <sha>:data/notify_state.json > data/notify_state.json     # a versão publicada mais recente
git add data/notify_state.json && git commit -m "data: repor notify_state.json a partir de <sha>"
```

Um estado anterior ao registo é aceite: na execução seguinte, `notify.reconcile` repõe a partir de
`data/notify_log.jsonl` os resultados que o estado não conhece, e marca como incertas (nunca reenviadas) as intenções
sem resultado.

Só numa instalação **nova** (sem `notify_state.json` nem `notify_log.jsonl`): `python -m scangoal.notify --init-state`.

---

## 4. Sessão Telegram perdida (`TG_SESSION`)

**Sintoma.** Mensagem no Telegram "Sessão Telegram invalidada (AUTH_KEY_UNREGISTERED | SESSION_REVOKED | …)" e a
recolha de mensagens do ScanGoal parada. A sessão é revogada pelo Telegram (por exemplo, ao terminar sessões noutros
dispositivos ou por uso simultâneo em dois sítios).

**Recuperar.**

1. Num computador teu (não no GitHub), na pasta do repositório:
   ```bash
   pip install -r requirements.txt qrcode
   python3 scripts/authorize_qr.py
   ```
   O script pede o API ID e o API HASH da conta. Ler o código QR com a app do Telegram
   (Configurações → Dispositivos → Conectar dispositivo).
2. Copiar a linha impressa depois de `AUTORIZADO. TG_SESSION:` para o segredo **TG_SESSION** do repositório
   (GitHub → Settings → Secrets and variables → Actions). É acesso total à conta: não colar em chats, issues nem
   ficheiros.
3. Correr o workflow `collect` à mão (Actions → collect → Run workflow) e confirmar que a recolha volta a trazer
   mensagens.
4. Não usar a mesma sessão em dois sítios ao mesmo tempo (`SESSION_IN_USE`, `AUTH_KEY_DUPLICATED`).

---

## 5. Publicação bloqueada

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

## 6. Recolha OddsPapi por juntar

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

## 7. Cross-Market Lab parado

**Sintoma.** A página do Lab diz «Atrasado», ou `cross-market-lab` está a vermelho.

**Efeito.** Só no Lab. As recolhas, os alertas e as outras páginas não dependem dele.

**Recuperar.** Correr o `cross-market-lab` à mão. Depois de uma pausa, lê versões intermédias que a recolha publicou (até 12, de 2,5 em
2,5 h) para não perder jogos. Os que ainda assim faltarem contam como perdidos e aparecem no separador Sinais.

**«O protocolo mudou a meio do teste».** `cross_market/protocolo.json` não é o que está no registo. Repor o ficheiro. Se a mudança for
de propósito, é um teste novo: outro protocolo, outro registo e jogos ainda não usados.
