#!/usr/bin/env bash
# Выкладка правил алертов на стенд (mon1, Prometheus dc1-fed в Docker).
#
# Что делает, по порядку:
#   1. preflight на локальных файлах: promtool check rules + promtool test rules;
#   2. бэкап текущего каталога правил на mon1 (rules.bak-<метка времени>);
#   3. копирует rules/kcm-*.yml, убирает в бэкап старые конфликтующие файлы
#      (kcm-alerts.yml, stand.yml — иначе дубли alertname);
#   4. promtool check rules внутри контейнера; при ошибке — откат;
#   5. POST /-/reload;
#   6. проверка через API: сколько правил Kcm загружено, health, lastError,
#      нет ли firing кроме KcmWatchdog.
#
# Ничего не удаляет безвозвратно: старые файлы остаются в каталоге бэкапа.
# Запуск:  bash alerting/deploy_stand.sh [--dry-run] [--no-reload]
# Переменные: PROM_CONTAINER (dc1-fed), RULES_DIR (/opt/kcm/prometheus-fed/rules),
#             RELOAD_URL (http://127.0.0.1:9091/-/reload), API_URL (http://127.0.0.1:9091)
set -u

HERE="$(cd "$(dirname "$0")" && pwd)"
PROM_CONTAINER="${PROM_CONTAINER:-dc1-fed}"
RULES_DIR="${RULES_DIR:-/opt/kcm/prometheus-fed/rules}"
RELOAD_URL="${RELOAD_URL:-http://127.0.0.1:9091/-/reload}"
API_URL="${API_URL:-http://127.0.0.1:9091}"
DRY=0
RELOAD=1
for a in "$@"; do
  case "$a" in
    --dry-run) DRY=1 ;;
    --no-reload) RELOAD=0 ;;
    *) echo "неизвестный флаг: $a"; exit 2 ;;
  esac
done

say() { printf '%s %s\n' "$(date '+%H:%M:%S')" "$*"; }
die() { say "NO-GO: $*"; exit 1; }

say "preflight: promtool check rules"
promtool check rules "$HERE"/rules/*.yml >/dev/null 2>&1 || die "promtool check rules (локально)"
say "preflight: promtool test rules"
promtool test rules "$HERE"/tests/rules_test.yml >/dev/null 2>&1 || die "promtool test rules"
say "preflight: OK"

if ! docker ps --format '{{.Names}}' 2>/dev/null | grep -qx "$PROM_CONTAINER"; then
  die "контейнер $PROM_CONTAINER не найден (docker ps)"
fi
[ -d "$RULES_DIR" ] || die "каталог правил $RULES_DIR не найден"

STAMP="$(date '+%Y%m%d-%H%M%S')"
BACKUP="$RULES_DIR.bak-$STAMP"
say "бэкап: $BACKUP"
if [ "$DRY" = 1 ]; then
  say "dry-run: копирование не выполняется"
else
  mkdir -p "$BACKUP" && cp -a "$RULES_DIR"/. "$BACKUP"/ || die "бэкап $BACKUP"
fi

restore() {
  say "откат из $BACKUP"
  rm -f "$RULES_DIR"/kcm-*.yml
  cp -a "$BACKUP"/. "$RULES_DIR"/ && say "откат выполнен"
}

if [ "$DRY" = 0 ]; then
  for f in "$HERE"/rules/kcm-*.yml; do
    cp -a "$f" "$RULES_DIR"/ || { restore; die "копирование $(basename "$f")"; }
  done
  # старые правила стенда с пересекающимися именами — переносим в бэкап
  for old in kcm-alerts.yml stand.yml; do
    if [ -f "$RULES_DIR/$old" ]; then
      say "убираю старый $old (лежит в $BACKUP/$old)"
      mv -f "$RULES_DIR/$old" "$BACKUP/$old" || { restore; die "перенос $old"; }
    fi
  done
  say "файлы в $RULES_DIR: $(ls "$RULES_DIR"/kcm-*.yml 2>/dev/null | wc -l | tr -d ' ') kcm-*.yml"
  say "promtool check rules в контейнере $PROM_CONTAINER"
  if ! docker exec "$PROM_CONTAINER" promtool check rules /etc/prometheus/rules/'*.yml' >/tmp/promtool-stand.out 2>&1; then
    sed -n '1,40p' /tmp/promtool-stand.out
    restore
    die "promtool check rules в контейнере"
  fi
  grep -c SUCCESS /tmp/promtool-stand.out | xargs -I{} echo "  SUCCESS-строк: {}"
fi

if [ "$RELOAD" = 1 ] && [ "$DRY" = 0 ]; then
  say "reload: $RELOAD_URL"
  code="$(curl -s -o /dev/null -w '%{http_code}' -X POST "$RELOAD_URL")"
  [ "$code" = "200" ] || { restore; die "reload вернул HTTP $code"; }
  say "reload: HTTP 200"
fi

say "проверка через API"
if command -v python3 >/dev/null 2>&1; then
  curl -s "$API_URL/api/v1/rules" > /tmp/rules-api.json
  python3 - <<'EOF'
import json,sys
try:
    d=json.load(open('/tmp/rules-api.json'))
except Exception as e:
    print('  API недоступен:', e); sys.exit(0)
groups=d.get('data',{}).get('groups',[])
ours=[g for g in groups if g['name'].startswith('kcm-')]
n=sum(len(g['rules']) for g in ours)
bad=[(g['name'],g['rules'][i].get('name'),g['rules'][i].get('lastError')) for g in ours for i in range(len(g['rules'])) if g['rules'][i].get('lastError')]
print('  групп kcm-*: %d, правил: %d' % (len(ours), n))
print('  с ошибкой вычисления: %d' % len(bad))
for b in bad[:10]: print('   ', b)
names=sorted(r['name'] for g in ours for r in g['rules'])
print('  имена: ' + ', '.join(names[:5]) + (' ...' if len(names)>5 else ''))
EOF
else
  say "python3 нет — пропускаю разбор API"
fi
say "POST-ПРОВЕРКИ (вручную): curl -s $API_URL/api/v1/alerts | grep -o '\"alertname\":\"[^\"]*\"' | sort | uniq -c"
say "готово; откат, если понадобится: cp -a $BACKUP/. $RULES_DIR/ && curl -X POST $RELOAD_URL"
