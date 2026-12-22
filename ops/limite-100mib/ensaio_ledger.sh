#!/usr/bin/env bash
# Prova 3: o ledger publicado refaz-se byte a byte a partir dos ramos ledger-fonte-*, inteiros e em partes.
#   PY=python3.12 ensaio_ledger.sh PASTA_DE_TRABALHO
# O commit f1c56b5e tem os outros ficheiros de entrada (report.json, mensagens, resultados) com os SHA-256 do manifesto.
# `origin/pinnacle-dados` e `origin/pinnapi-dados` apontam aí para os ramos congelados: o build corre sem argumentos.
set -euo pipefail
raiz=$(git rev-parse --show-toplevel) aqui=$(cd "$(dirname "$0")" && pwd) t=$1 py=${PY:-python3.12} base=f1c56b5ea4f37ade91dfba4d4ca37ef1bd87900a
fontes=${FONTES:-refs/remotes/origin/ledger-fonte}
rm -rf "$t"; mkdir -p "$t"
for forma in inteiro partes; do
  d=$t/$forma
  git init -q "$d"
  git -C "$d" fetch -q --depth 1 "$raiz" "$base" && git -C "$d" checkout -q FETCH_HEAD
  # código de hoje, dados de 13/12
  rm -rf "$d/scripts" "$d/scangoal"; cp -r "$raiz/scripts" "$raiz/scangoal" "$d/"
  for par in "pinnacle:$fontes-oddspapi-2026-12-12" "pinnapi:$fontes-pinnapi-2026-12-13"; do
    n=${par%%:*} ref=${par#*:}
    git -C "$d" fetch -q --depth 1 "$raiz" "$ref:refs/congelado/$n"
    if [ $forma = inteiro ]; then git -C "$d" update-ref "refs/remotes/origin/$n-dados" "refs/congelado/$n"; continue; fi
    p=$t/$n; mkdir -p "$p"
    git -C "$d" show "refs/congelado/$n:$n.json" > "$p/$n.json"
    git -C "$d" show "refs/congelado/$n:${n}_estado.json" > "$t/${n}_estado.json"
    "$py" -I "$aqui/estado_partes.py" separar "$t/${n}_estado.json" "$p/${n}_estado"
    "$py" -I "$aqui/estado_partes.py" marcador "${n}_estado.json" "$p/${n}_estado.json"
    export GIT_INDEX_FILE=$t/indice-$n
    git --git-dir="$d/.git" --work-tree="$p" add -A .
    c=$(git --git-dir="$d/.git" -c user.name=x -c user.email=x@x commit-tree "$(git --git-dir="$d/.git" write-tree)" -m partes)
    unset GIT_INDEX_FILE
    git -C "$d" update-ref "refs/remotes/origin/$n-dados" "$c"
  done
  if [ $forma = partes ]; then
    # a mudança prevista no build_ledger.py: ler o ficheiro inteiro ou as partes
    cp "$aqui/estado_partes.py" "$d/scripts/"
    "$py" - "$d/scripts/build_ledger.py" <<'P'
import sys
p = sys.argv[1]; s = open(p, encoding='utf-8').read()
a = "    return git_show(ref), ref\n"
assert s.count(a) == 1
s = s.replace(a, "    ramo, nome = ref.split(':', 1)\n    if nome in (*ep.ESTADOS, ep.ARQUIVO):\n        try:\n            return ep.ler(ep.Ref(ramo), nome), ref\n"
              "        except ep.Erro as e:\n            raise SystemExit('não consegui ler %s: %s' % (ref, e))\n" + a)
s = s.replace("import markets as mkt  # noqa: E402\n", "import estado_partes as ep  # noqa: E402\nimport markets as mkt  # noqa: E402\n")
open(p, 'w', encoding='utf-8').write(s)
P
  fi
  (cd "$d" && "$py" scripts/build_ledger.py --out-dir "$t/saida-$forma" | sed "s/^/$forma: /")
done
mal=0
for f in picks_ledger.csv reconciliacao.csv fontes_manifest.json; do
  git -C "$raiz" show "$base:data/ledger/$f" > "$t/publicado-$f"
  for forma in inteiro partes; do
    if cmp -s "$t/publicado-$f" "$t/saida-$forma/$f"; then echo "igual byte a byte ao publicado ($forma): $f $(sha256sum < "$t/publicado-$f" | cut -c1-12)"
    else echo "DIFERENTE ($forma): $f"; mal=1; fi
  done
done
exit $mal
