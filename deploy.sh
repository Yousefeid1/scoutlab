#!/usr/bin/env bash
# رفع المشروع على GitHub في أمر واحد، وبعدها يطبع لينك النشر بضغطة واحدة على Render.
# الاستخدام:  ./deploy.sh https://github.com/<اسمك>/scoutlab
set -euo pipefail
REPO="${1:-}"
if [ -z "$REPO" ]; then
  echo "الاستخدام: ./deploy.sh https://github.com/<اسمك>/<اسم-المستودع>" >&2
  exit 1
fi
cd "$(dirname "$0")"
if [ ! -d .git ]; then
  git init -q -b main
fi
git add -A
git -c user.name="${GIT_NAME:-ScoutLab}" -c user.email="${GIT_EMAIL:-scoutlab@example.com}" \
    commit -q -m "${COMMIT_MSG:-ScoutLab}" || echo "(مفيش تغييرات جديدة)"
git remote remove origin >/dev/null 2>&1 || true
git remote add origin "$REPO"
git push -u origin main
cat <<TXT

تمام. افتح الرابط ده واضغط Apply مرة واحدة:

  https://render.com/deploy?repo=${REPO}

هتلاقي الرابط العام بعد البناء بالشكل https://scoutlab-xxxx.onrender.com
اتأكد إن https://scoutlab-xxxx.onrender.com/health بيرد ok
TXT
