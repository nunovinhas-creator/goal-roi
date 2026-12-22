#!/usr/bin/env bash
# Publica ficheiros num ramo de dados como um único commit sem histórico, sem `push -f` às cegas e sem mexer na pasta
# de trabalho (os passos seguintes do workflow continuam a ter o código).
#
#   scripts/publish_data_branch.sh BRANCH LEASE_FILE MESSAGE FILE...
#
# LEASE_FILE guarda o SHA que o ramo tinha quando o estado foi lido. O push usa --force-with-lease com esse SHA:
# se outra execução publicou entretanto, o push é recusado em vez de apagar o trabalho dela. Vazio ou ausente = o ramo
# ainda não existia. Depois de publicar, LEASE_FILE passa a ter o SHA novo (para uma segunda publicação na mesma execução).
# Os estados e o arquivo de fechos vão em partes por dia (scripts/estado_partes.py). ESTADO_FORMATO escolhe a forma: duplo
# (por omissão: ficheiro inteiro + partes), partes (marcador + partes) ou inteiro (só o ficheiro inteiro, para voltar atrás).
# Antes do commit, a barreira compara-os com os desse SHA: se fossem perder jogos ou fechos já publicados, ou se algum
# ficheiro se aproximasse dos 100 MiB que o GitHub recusa, não publica nada e o ramo fica como estava.
set -euo pipefail
branch=$1 lease_file=$2 message=$3
shift 3
[ "$#" -gt 0 ] || { echo "publish_data_branch: sem ficheiros" >&2; exit 2; }
expected=$(cat "$lease_file" 2>/dev/null || true)
partes=$(dirname "$0")/estado_partes.py
for f in "$@"; do
  [ -f "$f" ] || { echo "::error title=Publicação bloqueada::${f##*/} não existe. O ramo fica como estava."; exit 1; }
done
gitdir=$(git rev-parse --absolute-git-dir)
stage=$(mktemp -d)
index=$(mktemp -u)
trap 'rm -rf "$stage" "$index"' EXIT
cp -- "$@" "$stage"/
python3 -I "$partes" preparar "${ESTADO_FORMATO:-duplo}" "$stage"
python3 -I "$partes" verificar "$expected" "$stage"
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
