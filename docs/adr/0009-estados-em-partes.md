# 0009 — Estados e arquivo de fechos em partes por dia

**Contexto.** O GitHub avisa a partir de 50 MiB por ficheiro e recusa a partir de 100. Em 22/12/2026, `pinnacle_estado.json` tem
54 MiB, `pinnapi_estado.json` 39 e `closes_archive.jsonl` 16. Ao ritmo medido, os três chegam aos 100 MiB em Janeiro de 2027.

**Decisão.** Nos ramos de dados, cada um destes ficheiros é guardado em partes: os jogos por dia de início, os fechos por dia de
arquivo e cada uma das outras chaves do estado num ficheiro. Um índice guarda a ordem e o SHA-256 de cada parte e do ficheiro inteiro.
`scripts/estado_partes.py` separa ao publicar e junta ao ler. Os programas continuam a trabalhar com o ficheiro inteiro.

As partes têm os bytes originais e a leitura só entrega o ficheiro se o SHA-256 do inteiro for o do índice.

`ESTADO_FORMATO` (variável do repositório) escolhe o que se publica:

| Valor | No ramo | Para quê |
|---|---|---|
| `duplo` (por omissão) | Ficheiro inteiro + partes | Passagem: o código anterior ainda lê o ramo |
| `partes` | Marcador + partes | Sem ficheiros perto do limite |
| `inteiro` | Só o ficheiro inteiro | Voltar atrás |

Em `duplo`, um ficheiro acima de 80 MiB passa sozinho a marcador + partes, e os outros ficam como estão. Assim, a passagem não
depende de alguém mudar a variável a tempo. Mudá-la à mão só serve para antecipar a passagem ou para voltar atrás.

O marcador ocupa o lugar do ficheiro inteiro. Sem ele, uma execução atrasada com o código anterior não encontrava o ficheiro,
recomeçava do zero e publicava um estado vazio, porque a barreira de então tratava um ficheiro ausente como novo.

**Rejeitado.** Comprimir num só ficheiro ou partir por mês (voltava ao limite em menos de um ano); Git LFS ou outro alojamento (mais
uma credencial); apagar jogos antigos (o Backtest, o cérebro e o ledger usam-nos).

**Consequências.** Voltar a `inteiro` só é possível enquanto o ficheiro tiver menos de 95 MiB, e a `duplo` enquanto tiver menos de 80. Os ramos congelados
`ledger-fonte-*` continuam no formato antigo, que a leitura aceita sempre. O tempo e a memória continuam a crescer com o número de
jogos: isso não muda. Plano, medições e ensaios em `ops/limite-100mib/` no ramo
`arquivo/antes-da-limpeza-2026-12-28`.
