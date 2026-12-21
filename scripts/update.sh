#!/bin/bash
# Mise à jour : parcourt la liste Challonge page par page tant qu'il y a du nouveau,
# télécharge seulement les tournois absents du cache (ou modifiés s'ils n'étaient pas clôturés),
# puis recalcule l'ELO dans data/. Clé API dans la variable CHALLONGE_KEY.
set -euo pipefail
cd "$(dirname "$0")/.."
K="${CHALLONGE_KEY:?CHALLONGE_KEY manquante}"; C=cache; n=0
mkdir -p $C/t
H=(-H "Authorization-Type: v1" -H "Authorization: $K" -H "Content-Type: application/vnd.api+json" -H "Accept: application/json")
for p in 1 2 3 4 5 6 7 8 9 10; do
  curl -sf "${H[@]}" "https://api.challonge.com/v2.1/tournaments.json?page=$p&per_page=25" -o /tmp/list.json; n=$((n+1))
  todo=$(python3 -I - "$C" <<'PY'
import json,os,sys
from datetime import datetime as D
C=sys.argv[1]
for t in json.load(open('/tmp/list.json'))['data']:
  f=os.path.join(C,'t',t['id']+'.json')
  if not os.path.exists(f): print(t['id']); continue
  c=json.load(open(f))['tournament']
  a=D.fromisoformat(c['updated_at']); b=D.fromisoformat(t['attributes']['timestamps']['updated_at'].replace('Z','+00:00'))
  if c['state']!='complete' and abs((a-b).total_seconds())>1: print(t['id'])
PY
)
  [ -z "$todo" ] && break
  for id in $todo; do
    curl -sf "https://api.challonge.com/v1/tournaments/$id.json?api_key=$K&include_participants=1&include_matches=1" -o $C/t/$id.json.tmp && mv $C/t/$id.json.tmp $C/t/$id.json
    n=$((n+1)); echo "téléchargé $id"
  done
done
# Tournois d'autres organisateurs (externes.txt, un lien Challonge par ligne), téléchargés une seule fois
mkdir -p $C/externes
while read -r l; do
  slug=$(echo "$l" | sed -E 's/#.*//; s#^https?://##; s#^[^/]*challonge\.com/##; s#^[a-z][a-z]/##; s#/.*##; s/[[:space:]]//g')
  [ -z "$slug" ] && continue
  [ -e "$C/externes/$slug" ] && continue
  if curl -sf "https://api.challonge.com/v1/tournaments/$slug.json?api_key=$K&include_participants=1&include_matches=1" -o /tmp/ext.json; then
    id=$(python3 -I -c 'import json,sys;print(json.load(open(sys.argv[1]))["tournament"]["id"])' /tmp/ext.json)
    [ -e "$C/t/$id.json" ] || cp /tmp/ext.json "$C/t/$id.json"
    echo "$id" > "$C/externes/$slug"; echo "externe $slug -> $id"
  else echo "externe $slug : échec (privé ou introuvable ?)"; fi
  n=$((n+1))
done < externes.txt
echo "requêtes Challonge : $n"
python3 -I scripts/elo.py "$PWD/$C" "$PWD/data"
