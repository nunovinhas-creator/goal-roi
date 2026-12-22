#!/usr/bin/env bash
# PROTÓTIPO (Tarefa 3) do scripts/publish_data_branch.sh. Mesmos argumentos; os workflows não mudam a publicação.
# ESTADO_FORMATO: duplo (ficheiro inteiro + partes), partes (marcador + partes) ou inteiro (como hoje, para voltar atrás).
set -euo pipefail
branch=$1 lease_file=$2 message=$3
shift 3
[ "$#" -gt 0 ] || { echo "publish_data_branch: sem ficheiros" >&2; exit 2; }
partes=$(cd "$(dirname "$0")" && pwd)/estado_partes.py
expected=$(cat "$lease_file" 2>/dev/null || true)
gitdir=$(git rev-parse --absolute-git-dir)
stage=$(mktemp -d)
index=$(mktemp -u)
trap 'rm -rf "$stage" "$index"' EXIT
cp -- "$@" "$stage"/
formato=${ESTADO_FORMATO:-duplo}
case $formato in duplo|partes|inteiro) ;; *) echo "::error::ESTADO_FORMATO desconhecido: $formato"; exit 2 ;; esac
if [ "$formato" != inteiro ]; then
  for f in pinnacle_estado.json pinnapi_estado.json closes_archive.jsonl; do
    [ -f "$stage/$f" ] || continue
    python3 -I "$partes" separar "$stage/$f" "$stage/${f%.*}"
    if [ "$formato" = partes ]; then python3 -I "$partes" marcador "$f" "$stage/$f"; fi
  done
fi
if [ -n "$expected" ]; then python3 -I "$partes" verificar "$expected" "$stage"; fi
export GIT_INDEX_FILE=$index
(cd "$stage" && git --git-dir="$gitdir" --work-tree=. add -A .)
tree=$(git --git-dir="$gitdir" write-tree)
commit=$(GIT_AUTHOR_NAME="${PUBLISH_NAME:-goal-roi-data}" GIT_AUTHOR_EMAIL="${PUBLISH_EMAIL:-goal-roi-data@users.noreply.github.com}" \
         GIT_COMMITTER_NAME="${PUBLISH_NAME:-goal-roi-data}" GIT_COMMITTER_EMAIL="${PUBLISH_EMAIL:-goal-roi-data@users.noreply.github.com}" \
         git --git-dir="$gitdir" commit-tree "$tree" -m "$message")
unset GIT_INDEX_FILE
git --git-dir="$gitdir" push --force-with-lease="refs/heads/$branch:$expected" origin "$commit:refs/heads/$branch"
echo "$commit" > "$lease_file"
echo "publicado $branch $commit"
