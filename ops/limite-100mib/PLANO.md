# Tarefa 3 — limite de 100 MiB por ficheiro no GitHub

Plano aprovado em 22/12/2026, sobre `preparacao/fontes` (#252). A fase A está feita neste ramo; os ensaios abaixo correm o código final
(`scripts/estado_partes.py` e os workflows tal como estão). Nada foi publicado nos ramos de dados.

## Resumo

- **Três ficheiros chegam aos 100 MiB em Janeiro**, não só os dois estados: `pinnacle_estado.json` (6 a 12/01),
  `pinnapi_estado.json` (20 a 23/01) e `closes_archive.jsonl` (24 a 27/01).
- **Solução:** guardar cada um em partes por dia, com um índice. O maior ficheiro passa de 54 para 10 MiB. Os programas
  continuam a ler e a escrever o ficheiro inteiro na máquina da execução; só mudam a leitura do ramo e a publicação.
- **Passagem em duas fases, com uma variável.** Voltar atrás é mudar a variável, enquanto o ficheiro inteiro couber no GitHub.
- **Datas:** fase A até 28/12, fase B a 30 ou 31/12 e o mais tardar a 3/01.
- **Actualização de 22/12 à noite:** a passagem é automática. Um ficheiro acima de 80 MiB vai só em partes, sem mudar a variável
  (ADR 0009). A fase B descrita abaixo só é precisa para antecipar.

Se nada for feito, o GitHub recusa a publicação, o ramo fica como está e as execuções ficam vermelhas. Não se apagam dados
publicados, mas as entregas da recolha só duram 7 dias. Travão de emergência: desactivar `oddspapi-recolha`, que pára o
crescimento do primeiro ficheiro.

## O formato

```
pinnacle-dados/
  pinnacle.json, pinnacle_hist.json        iguais a hoje (a página não muda)
  pinnacle_estado.json                     fase A: o ficheiro inteiro; fase B: um marcador de 60 bytes
  pinnacle_estado/indice.json              ordem dos jogos, SHA-256 de cada parte e do ficheiro inteiro
  pinnacle_estado/topo/CHAVE.json          cada chave que não é `games`
  pinnacle_estado/jogos/AAAA-MM-DD.json    os jogos com início nesse dia, um por linha
pinnapi-dados/
  pinnapi_estado/…                         igual
  closes_archive/fechos/AAAA-MM-DD.jsonl   as linhas arquivadas nesse dia
```

As partes guardam os bytes originais, sem voltar a escrever o JSON. A leitura só entrega o ficheiro se o SHA-256 do inteiro
for o do índice. A barreira antes de publicar continua a recusar a perda de jogos ou fechos, e passa também a recusar ficheiros
acima de 95 MiB, com aviso aos 50.

**Rejeitado.** Comprimir num só ficheiro: a OddsPapi voltava ao limite em menos de um ano. Partes por mês: um mês da OddsPapi já anda
pelos 43 a 68 MiB. Git LFS ou outro alojamento: mais uma dependência e mais uma credencial. Apagar jogos antigos: o Backtest,
o cérebro e o ledger usam-nos.

## 1. Passagem e regresso

| Fase | O que se faz | O que fica no ramo | Voltar atrás |
|---|---|---|---|
| **A** (PR, até 28/12) | Ler as duas formas; escrever as duas | Inteiro + partes | `ESTADO_FORMATO=inteiro`, ou reverter a PR |
| **B** (30 ou 31/12, máximo 3/01) | `ESTADO_FORMATO=partes`, sem PR | Marcador + partes | `ESTADO_FORMATO=duplo` ou `inteiro` |

`ESTADO_FORMATO` é uma variável do repositório (Settings → Secrets and variables → Actions → Variables). Vazia, vale `duplo`.

**Condições para passar à fase B:** 3 dias de execuções verdes na fase A e nenhuma execução criada antes da PR da fase A ainda na
fila. Não se espera pela primeira recolha de Janeiro.

**Limite do regresso.** Voltar ao ficheiro inteiro só é possível enquanto ele tiver menos de 95 MiB, porque a barreira recusa
publicar acima disso. Para a OddsPapi, esse dia cai entre 5 e 9/01; para a pinnapi, entre 18 e 21/01; para os fechos, entre 22 e
25/01. Depois disso, volta-se atrás no código mas não no formato. Os dados não ficam presos: `estado_partes.py ler` dá sempre o
ficheiro inteiro, com o SHA-256 conferido.

**O risco principal são as execuções antigas na fila.** O `pinnapi-live` pede sempre a seguinte, que pode ter o código de
antes. Sem cuidado, essa execução não encontrava o estado, começava do zero e publicava um estado vazio, porque a barreira de hoje trata um
ficheiro ausente como novo. É por isso que a fase A mantém o ficheiro inteiro e a fase B deixa um marcador, que a barreira antiga recusa.

**Ensaio** (`ensaio_passagem.py`): repositório local com os dois ramos reais, os passos tirados dos workflows, as duas
publicações ao mesmo tempo, sem rede nem chaves. «Antigo» é o commit `c659d1e`, o último da #252.

| Etapa | OddsPapi | pinnapi |
|---|---|---|
| Código de hoje | publica | publica |
| A: escreve as duas formas | publica | publica |
| A: execução antiga na fila | publica o inteiro | publica o inteiro |
| A: a seguinte recompõe as partes | publica | publica |
| B: só partes, duas vezes seguidas | publica | publica |
| B: execução antiga atrasada | **pára, ramo intacto** | **pára, ramo intacto** |
| B: recolha antiga atrasada | **pára sem pedidos à OddsPapi** | — |
| B: a seguinte continua | publica | publica |
| Recolha nova, em todas as etapas | lê o estado; sem rede, fica vermelha | — |
| Regresso ao inteiro, e depois código antigo | publica | publica |

No fim das 10 etapas: 7 765 e 4 226 jogos, os mesmos do início, sem nenhum campo mudado; o arquivo de fechos começa pelos mesmos bytes.
Uma execução antiga atrasada na fase B fica vermelha, mas a cadeia continua: o passo que pede a seguinte corre sempre.

## 2. Nenhum jogo ou campo se perde

`ensaio_perdas.py`, em Python 3.12.3. Separar e juntar dá os mesmos bytes. Um leitor à parte, que só abre os JSON das partes,
encontra os mesmos jogos, campos e valores, comparados um a um.

| Ficheiro | Jogos ou fechos | Campos | Valores | SHA-256 |
|---|---|---|---|---|
| OddsPapi, 22/12 | 7 765 | 143 279 | 4 027 059 | `8d68daadd340` igual |
| pinnapi, 22/12 | 4 226 | 103 230 | 2 548 600 | `e78ba410e3ec` igual |
| Arquivo de fechos, 22/12 | 37 829 | — | — | `b9fe95c94a5a` igual |
| OddsPapi, 12/12 | 3 498 | 59 984 | 1 900 978 | `f3c03889ff43` igual |
| pinnapi, 13/12 | 1 459 | 31 126 | 1 168 312 | `82c75b3cf331` igual |

- 7 estragos por ficheiro (parte apagada, cortada ou alterada, jogo retirado, índice estragado): todos recusados.
- `tests/test_estado_partes.py`: a barreira recusa um jogo perdido, um fecho perdido e um fecho alterado, nas 9 combinações de formato
  publicado e novo. Aceita jogos e fechos a mais. Passa em 3.12.3 e 3.11.
- Isto fica em produção: cada publicação junta as partes e compara com o original antes do commit.

## 3. O ledger refaz-se byte a byte

`ensaio_ledger.sh`, em Python 3.12.3, com o código de hoje e as fontes dos ramos `ledger-fonte-oddspapi-2026-12-12` e
`ledger-fonte-pinnapi-2026-12-13`. Corre duas vezes: com os ramos como estão e com os estados passados a partes.

| Ficheiro publicado | A partir dos inteiros | A partir das partes |
|---|---|---|
| `picks_ledger.csv` (11 681 picks) | igual | igual (`b0951cdd97c2`) |
| `reconciliacao.csv` (178 linhas, 0 falhas) | igual | igual (`9fb6194faf42`) |
| `fontes_manifest.json` (SHA-256 das fontes) | igual | igual (`d3986ca3632b`) |

- Os dois ramos congelados **não se mexem**, e o leitor aceita sempre o formato antigo.
- Para o resultado ser igual ao publicado, os outros ficheiros de `data/` têm de ser os de 13/12 (commit `f1c56b5e`), porque o
  `report.json` mudou desde então. Já é assim hoje, com qualquer formato.

## 4. Tamanho previsto

`previsao.py`, com os ritmos medidos: OddsPapi 1,46 MB por dia de jogos, pinnapi 2,03 MB por dia, fechos 2,44 MB por dia. O
intervalo vai do ritmo médio ao máximo (OddsPapi com 250 jogos todos os dias; pinnapi com a semana mais cheia).

| MiB, sem comprimir | Hoje | 22/03/2027 | 22/12/2027 | Chega a 100 MiB |
|---|---|---|---|---|
| OddsPapi, total | 54 | 196 a 277 | 578 a 877 | 6 a 12/01 |
| pinnapi, total | 39 | 213 a 229 | 743 a 809 | 20 a 23/01 |
| Fechos, total | 16 | 226 a 249 | 867 a 960 | 24 a 27/01 |
| **Maior ficheiro com partes** | **10** | **cerca de 20** | **cerca de 72** | não chega em 12 meses |

- O maior dia de jogos tem 4,1 MiB e o maior dia de fechos 4,9 MiB. Não crescem com o tempo.
- O maior ficheiro passa a ser `topo/brain.json`, com as escolhas do cérebro: cerca de 72 MiB daqui a 12 meses. O aviso aos 50 MiB dá
  meses para o dividir.
- **A OddsPapi não cresce até 1/01.** A quota de Dezembro está gasta (240 de 250, com reserva de 10). Em Janeiro recolhe até 4 dias
  de jogos por dia até recuperar o atraso (01 a 08/11 e os dias desde 18/12), e por isso chega ao limite tão depressa.
- Pressupostos: recolha para trás até 01/11 (a variável `PINNACLE_BACKFILL_FROM` está vazia na recolha de 22/12) e as mesmas ligas.
  Pausas de campeonatos baixam os números.

**Fora desta tarefa, a decidir depois:** `pinnapi_hist.json`, que o telemóvel descarrega no Backtest, passa de 3,6 para cerca de 27 MiB em
3 meses e 98 em 12.

## 5. Tempo de cada execução e tamanho do repositório

**Tempo hoje**, medido no ensaio, em segundos por publicação. Em produção, a publicação demora 10 s nos dois workflows.

| Passo de publicar | Hoje | Fase A | Fase B |
|---|---|---|---|
| OddsPapi | 3 a 9 | 15 a 18 | 3 a 4 |
| pinnapi (primeira das duas) | 4 a 6 | 10 a 11 | 2 a 3 |

- Juntar as partes ao ler demora 0,5 s (OddsPapi), 0,4 s (pinnapi) e 0,1 s (fechos).
- **Descarregar o ramo:** igual a hoje se o servidor tiver os dados compactados (1,9 contra 2,7 s na OddsPapi). Se não tiver, mais 10 a
  12 s. Só se sabe no GitHub, e mede-se na fase A.

**Tempo no futuro.** Isto vem de haver mais jogos, não do formato: os programas abrem sempre o histórico todo.

| Computador do ensaio | Hoje | 3 meses | 12 meses |
|---|---|---|---|
| Abrir os dois estados | 1,9 s | 8 s | 26 s |
| Gerar o `pinnapi.json` (3 vezes por execução) | 0,8 s | 11 s | 34 s |
| Separar os três ficheiros | 3 s | 15 s | 58 s |
| Memória, no pico | 0,7 GiB | 3,1 GiB | 10 GiB |
| `pinnapi-live`, estimativa do total a mais | — | cerca de 1 min | 4 a 5 min |

O `pinnapi-live` demora hoje 21 min, com 19 de espera, e tem um limite de 30. **As partes resolvem o limite dos 100 MiB, não este.** Rever
quando uma execução passar os 24 min, o que se prevê na segunda metade de 2027. O primeiro candidato são as odds da 1xBet: 28 dos 54 MiB
da OddsPapi, guardadas e sem uso em nenhum cálculo.

**Repositório**, com 25 publicações reais de hoje (`ensaio_envios.py`), num clone raso como o dos workflows:

| Dados comprimidos | Hoje | Fase A | Fase B |
|---|---|---|---|
| Ramo `pinnacle-dados` | 12,6 MiB | 26,5 MiB | 15,3 MiB |
| Ramo `pinnapi-dados` | 7,0 MiB | 11,0 MiB | 8,0 MiB |
| Cada publicação seguinte, mediana | 1 a 2 KiB | 1 a 3 KiB | 1 KiB |

- A passagem acrescenta cerca de 18 MiB, uma vez. O repositório tem hoje cerca de 545 MiB, segundo o GitHub.
- Hoje foi um dia sem recolha nova. Com recolha, cada dia de jogos da OddsPapi acrescenta cerca de 0,4 MiB, em qualquer formato.
- Os dois ramos juntos, comprimidos: cerca de 20 MiB hoje, 120 em 3 meses e 400 em 12. O `pinnapi-live` descarrega os dois em cada execução.

## O que muda na fase A

| Ficheiro | Mudança |
|---|---|
| `scripts/estado_partes.py` | Novo: separa, junta e verifica |
| `scripts/publish_data_branch.sh` | Separa e verifica antes do commit; mesmos argumentos |
| `scripts/check_data_publication.py` | Substituído por `estado_partes.py verificar`, que também recusa a falta de um ficheiro já publicado |
| `pinnacle-drops.yml`, `pinnapi-live.yml` | `git show REF:NOME` passa a `estado_partes.py ler REF NOME`; recebem `ESTADO_FORMATO` |
| `pinnapi-live.yml` | Se o próprio estado não se ler, pára antes de gastar pedidos (hoje segue com um estado vazio até à barreira) |
| `oddspapi-recolha.yml` | A mesma leitura; `estado_partes.py` entra nos ficheiros com SHA-256 fixado |
| `scripts/build_ledger.py` | Lê as duas formas |
| `oddspapi_recolha.py`, `pinnacle_drops.py` | Commit à parte: vermelho se a conta não for lida e nada for recolhido |
| Testes, ADR 0002, 0005 e 0009, `architecture.md`, `environment.md`, `runbooks.md` | Actualizados |

O ramo `cross-market-lab`, em espera, lê o ficheiro inteiro: na fase B tem de passar a usar `estado_partes.py ler`.

## Resultado com o código final

- Suite completa: 1 677 testes em Python 3.12.3 e 3.11, sem falhas nem testes saltados.
- Passagem (10 etapas), perdas e ledger repetidos em 3.12.3 com os scripts e os workflows deste ramo: todos passam.

## Por confirmar

- Os tempos de descarga e de envio no GitHub real. No ensaio, ler um ramo em partes chegou a demorar 23 a 33 s, porque o servidor local
  tem os objectos soltos. Se no GitHub também for assim, vê-se logo nas primeiras execuções da fase A, com o regresso à mão.
- Os ensaios correram sem rede e sem chaves: não há pedidos à OddsPapi, à pinnapi nem ao Telegram.

## Repetir os ensaios

Em Python 3.12.3, com os ficheiros dos ramos de dados numa pasta `D` e os ramos `pinnacle-dados`, `pinnapi-dados` e os dois
`ledger-fonte-*` já descarregados (`git fetch origin …`):

```
python3 -m unittest discover -s tests -p test_estado_partes.py
python3 ops/limite-100mib/ensaio_perdas.py D/pinnacle_estado.json D/pinnapi_estado.json D/closes_archive.jsonl
PY=python3 ops/limite-100mib/ensaio_ledger.sh PASTA_TEMPORARIA
python3 ops/limite-100mib/ensaio_passagem.py . PASTA_TEMPORARIA c659d1e      # ou o commit do main anterior a esta PR
python3 ops/limite-100mib/previsao.py D
python3 ops/limite-100mib/ensaio_tempos.py D/pinnacle_estado.json=pinnacle_estado.json 3.65
python3 ops/limite-100mib/ensaio_calculo.py D 3.65 8.4
```

`ensaio_envios.py` precisa de um repositório com publicações consecutivas; os SHA estão nos registos dos workflows
(«publicado RAMO SHA»). As pastas temporárias são apagadas no início.
