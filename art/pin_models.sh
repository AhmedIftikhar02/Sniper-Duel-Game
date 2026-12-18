#!/bin/sh
# Points index.html's MODELS_REV at the last commit that changed models/, so the game loads
# exactly those files from jsDelivr (https://cdn.jsdelivr.net/gh/<repo>@<commit>/models/).
#
# After rebuilding models:  commit models/  ->  git push  ->  sh art/pin_models.sh  ->  commit index.html  ->  git push
set -e
cd "$(dirname "$0")/.."
rev=$(git log -1 --format=%H -- models/)
[ -n "$rev" ] || { echo "no commit touches models/ yet"; exit 1; }
if [ -n "$(git status --porcelain -- models/)" ]; then
  echo "models/ has uncommitted changes: commit and push them first"; exit 1
fi
git fetch -q origin
if ! git branch -r --contains "$rev" | grep -q .; then
  echo "commit $rev is not on GitHub yet: run git push first"; exit 1
fi
sed -i.bak "s/^const MODELS_REV='[0-9a-f]*';/const MODELS_REV='$rev';/" index.html && rm -f index.html.bak
grep -q "MODELS_REV='$rev'" index.html || { echo "could not update MODELS_REV in index.html"; exit 1; }
echo "MODELS_REV -> $rev"
