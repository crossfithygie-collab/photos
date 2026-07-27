#!/bin/bash
# Publication de la galerie photos : crée le repo GitHub "photos",
# pousse le site, active GitHub Pages. Jeton lu depuis le trousseau macOS
# (même mécanisme que le blog) — il ne quitte pas cette machine.
set -euo pipefail
cd "$(dirname "$0")"

TOKEN=$(printf "protocol=https\nhost=github.com\n" | git credential fill | awk -F= '/^password=/{print $2}')
[ -n "$TOKEN" ] || { echo "❌ Pas de jeton GitHub dans le trousseau"; exit 1; }
AUTH="Authorization: token $TOKEN"
API="https://api.github.com"
OWNER="crossfithygie-collab"

echo "→ Création du repo $OWNER/photos…"
CODE=$(curl -s -o /tmp/resp.json -w "%{http_code}" -X POST "$API/user/repos" \
  -H "$AUTH" -H "Accept: application/vnd.github+json" \
  -d '{"name":"photos","description":"Galerie photos CrossFit Hygie (contenu chiffré)","has_issues":false,"has_wiki":false,"has_projects":false}')
if [ "$CODE" = "201" ]; then echo "  repo créé ✓"
elif grep -q "already exists" /tmp/resp.json; then echo "  repo déjà existant ✓"
else echo "❌ Échec création repo (HTTP $CODE)"; cat /tmp/resp.json; exit 1; fi

echo "→ Push du site…"
git remote get-url origin >/dev/null 2>&1 || git remote add origin "https://github.com/$OWNER/photos.git"
BRANCH=$(git branch --show-current)
git push -u origin "$BRANCH"

echo "→ Activation de GitHub Pages…"
CODE=$(curl -s -o /tmp/resp.json -w "%{http_code}" -X POST "$API/repos/$OWNER/photos/pages" \
  -H "$AUTH" -H "Accept: application/vnd.github+json" \
  -d "{\"source\":{\"branch\":\"$BRANCH\",\"path\":\"/\"}}")
if [ "$CODE" = "201" ]; then echo "  Pages activé ✓"
elif [ "$CODE" = "409" ]; then echo "  Pages déjà activé ✓"
else echo "❌ Échec activation Pages (HTTP $CODE)"; cat /tmp/resp.json; exit 1; fi

echo ""
echo "✅ Publié ! Le site sera en ligne d'ici 1 à 2 minutes :"
echo "   https://$OWNER.github.io/photos/"
