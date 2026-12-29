#!/usr/bin/env bash
# Traz para PASTA os dados de que o laboratório precisa. Só lê: não escreve em nenhum ramo.
#   bash research/blackbox/obter_dados.sh PASTA
# Usa as versões exactas da corrida de 29/12/2026. Os ramos de dados são reescritos a cada recolha; se o GitHub já tiver
# apagado uma versão, usa a actual e avisa: os números deixam de ser os dos relatórios.
set -euo pipefail
P="${1:?indicar a pasta de destino}"
R="$(git -C "$(dirname "$0")" rev-parse --show-toplevel)"
G="$P/git"                                              # repositório à parte: não mexe no clone de quem corre isto
mkdir -p "$P/fontes/series" "$P/europa"
if [ ! -d "$G" ]; then
  git init -q "$G"
  git -C "$G" remote add origin "$(git -C "$R" remote get-url origin)"
  git -C "$G" config gc.auto 0
fi

traz() {   # ramo, versão, destino
  local v="$2"
  if ! git -C "$G" fetch -q --depth 1 origin "$v" 2>/dev/null; then
    echo "AVISO: $1 já não tem a versão $v; uso a actual. Os resultados vão ser outros." >&2
    git -C "$G" fetch -q --depth 1 origin "$1"
    v="$(git -C "$G" rev-parse FETCH_HEAD)"
  fi
  mkdir -p "$3"
  git -C "$G" archive "$v" | tar -x -C "$3"
}
traz pinnapi-dados       3bcb152d86dad5f1efe4a64efbbad6aabc03b3eb "$P/fontes/pinnapi-dados"
traz pinnacle-dados      2706ecb4f78ca88f664af78b31c337e5b8b7296f "$P/fontes/pinnacle-dados"
traz cross-market-dados  c1702aab20bbdc06b60f368a4413cd90b8185436 "$P/fontes/cross-market-dados"
cp "$P"/fontes/cross-market-dados/*series*.jsonl.gz "$P/fontes/series/"

# os estados podem estar inteiros ou em partes: lê-os a ferramenta da produção, que confirma o SHA-256
for x in pinnapi pinnacle; do
  d="$P/fontes/$x-dados"
  python3 "$R/scripts/estado_partes.py" ler "$d" "${x}_estado.json" "$d/lido.json"
  mv "$d/lido.json" "$d/${x}_estado.json"
done

# séries de 22 a 28/12, que só existem em versões antigas do ramo
S="$P/fontes/series/blackbox-series-2026-12-28.jsonl.gz"
[ -f "$S" ] || python3 "$R/research/blackbox/recuperar_series.py" "$G" "$S" || echo "AVISO: séries de 22 a 28/12 incompletas. Os resultados vão ser outros." >&2

# Europa: football-data.co.uk, pelo espelho público já usado na auditoria de 21/12
if [ ! -d "$P/europa/fvd" ]; then
  git clone -q --filter=blob:none --no-checkout https://github.com/maparan1903-bit/futbol-veri-deposu "$P/europa/fvd"
  git -C "$P/europa/fvd" checkout -q 27fc089d0d1ae5d59ca3361eda069436d1b44853 -- data/fd
fi
echo "Dados em $P"
