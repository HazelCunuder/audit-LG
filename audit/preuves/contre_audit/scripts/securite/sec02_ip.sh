#!/bin/bash
# Usage: sec02_ip.sh PORT  -- lance 4 parties depuis 4 « clients » d'IP différentes (X-Forwarded-For)
PORT=$1; D=$(mktemp -d)
start() { # $1=jar $2=xff
  curl -s -c $D/$1 -b $D/$1 -H "X-Forwarded-For: $2" http://127.0.0.1:$PORT/ -o /dev/null
  tok=$(awk '/csrftoken/{print $7}' $D/$1)
  loc=$(curl -s -c $D/$1 -b $D/$1 -H "X-Forwarded-For: $2" -H "X-CSRFToken: $tok" -H "Referer: http://127.0.0.1:$PORT/" \
     --data-urlencode "pseudo=Joueur$1" -o /dev/null -w '%{redirect_url}' http://127.0.0.1:$PORT/nouvelle-partie/)
  echo "client $1 (XFF=$2) -> $loc"
  curl -s -c $D/$1 -b $D/$1 -H "X-Forwarded-For: $2" -H "X-CSRFToken: $tok" -H "Referer: http://127.0.0.1:$PORT/" -X POST -o /dev/null http://127.0.0.1:$PORT/abandonner/
}
for i in 1 2 3 4; do start c$i "203.0.113.$i"; done
echo "--- attaquant : 5 parties avec XFF falsifié (le proxy ajouterait l'IP réelle à droite)"
for i in 1 2 3 4 5; do start atk "198.51.100.$i, 192.0.2.66"; done
