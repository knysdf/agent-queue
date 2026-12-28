#!/usr/bin/env bash
# apply_required_config.sh — подготовка стенда под 8 REQUIRED-CONFIG правил.
# Запускать НА mon1 (и отдельно на mon2 для его федерации) от root.
# Идемпотентно, с бэкапом и откатом при ошибке reload. Ничего не удаляет без копии.
#
#   bash apply_required_config.sh [--apply] [--dir /opt/kcm] [--am-target am-1:9093]
#                                  [--am-container am-1] [--am-url http://127.0.0.1:9093]
#
# Без --apply печатает, что сделает (dry-run). С --apply — делает.
set -u

APPLY=0
AM_TARGET="am-1:9093"
AM_CONTAINER=""
AM_URL=""
KCM_DIR=""
while [ $# -gt 0 ]; do
  case "$1" in
    --apply) APPLY=1 ;;
    --am-target) AM_TARGET="$2"; shift ;;
    --am-container) AM_CONTAINER="$2"; shift ;;
    --am-url) AM_URL="$2"; shift ;;
    --dir) KCM_DIR="$2"; shift ;;
    -h|--help) sed -n '1,12p' "$0"; exit 0 ;;
    *) echo "неизвестный аргумент: $1"; exit 2 ;;
  esac
  shift
done

say()  { printf '%s\n' "$*"; }
run()  { if [ "$APPLY" = 1 ]; then eval "$@"; else say "  [dry] $*"; fi; }

# если не заданы явно — берём из --am-target (am-2:9093 -> контейнер am-2, URL на 127.0.0.1:9093)
[ -n "$AM_URL" ] || AM_URL="http://127.0.0.1:${AM_TARGET##*:}"
[ -n "$AM_CONTAINER" ] || AM_CONTAINER="${AM_TARGET%%:*}"

# --- где лежит проект compose ---
if [ -z "$KCM_DIR" ]; then
  KCM_DIR="$(docker inspect dc1-fed --format '{{ index .Config.Labels "com.docker.compose.project.working_dir" }}' 2>/dev/null || true)"
fi
[ -z "$KCM_DIR" ] && KCM_DIR="$(pwd)"
say "== каталог проекта: $KCM_DIR"
[ -d "$KCM_DIR" ] || { echo "каталог не найден: $KCM_DIR"; exit 1; }

FED_CFG="$KCM_DIR/prometheus-fed/prometheus.yml"
COMPOSE="$KCM_DIR/docker-compose.yml"
VEC_CFG="$KCM_DIR/vector/vector.toml"
NODE_DEFAULT="/etc/default/prometheus-node-exporter"
NGINX_CFG="$KCM_DIR/nginx/nginx.conf"
AM_CFG="$KCM_DIR/alertmanager/alertmanager.yml"
HERE="$(cd "$(dirname "$0")" && pwd)"

TS="$(date +%Y%m%d-%H%M%S)"
BACKUP="/root/kcm-stand-backup-$TS"
say "== бэкап в $BACKUP"
run "mkdir -p '$BACKUP'"
for f in "$FED_CFG" "$COMPOSE" "$VEC_CFG" "$NODE_DEFAULT" "$KCM_DIR/alertmanager/alertmanager.yml" "$KCM_DIR/nginx/nginx.conf"; do
  [ -f "$f" ] && run "cp -a '$f' '$BACKUP/$(basename "$f")'"
done
# каталог правил (внутри контейнера /etc/prometheus/rules)
RULES_DIR="$KCM_DIR/prometheus-fed/rules"
if [ -d "$RULES_DIR" ]; then
  run "cp -a '$RULES_DIR' '$BACKUP/rules'"
fi

# --- 1. правила ---
say "== 1. правила: 7 kcm-*.yml + старые в бэкап"
KIT_RULES="$HERE/../rules"
if [ -d "$KIT_RULES" ]; then
  run "mkdir -p '$RULES_DIR'"
  for f in "$KIT_RULES"/kcm-*.yml; do
    run "cp -a '$f' '$RULES_DIR/'"
  done
  for old in kcm-alerts.yml stand.yml; do
    if [ -f "$RULES_DIR/$old" ]; then
      run "mv '$RULES_DIR/$old' '$BACKUP/$old'"
    fi
  done
else
  say "  ВНИМАНИЕ: нет $KIT_RULES ($KIT_RULES) — правила не копируются (запустите из alerting/stand_kit/)"
fi

# --- 2. федерация: job alertmanager и vector ---
say "== 2. федерация: job alertmanager ($AM_TARGET) и vector"
if [ -f "$FED_CFG" ]; then
  if grep -q "job_name: alertmanager" "$FED_CFG"; then
    say "  job alertmanager уже есть"
  else
    if [ "$APPLY" = 1 ]; then
      printf '\n  # --- stand_kit: мониторинг самого конвейера ---\n  - job_name: alertmanager\n    static_configs:\n      - targets: ["%s"]\n        labels: {site: dc1, contour: na, env: prod}\n' "$AM_TARGET" >> "$FED_CFG"
    else
      say "  [dry] добавить job alertmanager -> $AM_TARGET"
    fi
  fi
  if grep -q "job_name: vector" "$FED_CFG"; then
    say "  job vector уже есть"
  else
    if [ "$APPLY" = 1 ]; then
      printf '  - job_name: vector\n    static_configs:\n      - targets: ["vector:9598"]\n        labels: {site: dc1, contour: na, env: prod}\n' >> "$FED_CFG"
    else
      say "  [dry] добавить job vector -> vector:9598"
    fi
  fi
fi

# --- 3. Vector: internal_metrics + prometheus_exporter ---
say "== 3. Vector: internal_metrics -> :9598"
if [ -f "$VEC_CFG" ]; then
  if grep -q "internal_metrics" "$VEC_CFG"; then
    say "  internal_metrics уже есть"
  else
    if [ "$APPLY" = 1 ]; then
      cat "$HERE/snippets/vector_internal.toml" >> "$VEC_CFG"
    else
      say "  [dry] дописать snippets/vector_internal.toml в $VEC_CFG"
    fi
  fi
else
  say "  ВНИМАНИЕ: $VEC_CFG не найден"
fi

# --- 4. postgres-exporter: --collector.postmaster ---
say "== 4. postgres-exporter: --collector.postmaster"
if [ -f "$COMPOSE" ]; then
  if grep -q "collector.postmaster" "$COMPOSE"; then
    say "  уже включён"
  else
    if [ "$APPLY" = 1 ]; then
      python3 - "$COMPOSE" <<'PY'
import re, sys
p = sys.argv[1]
s = open(p).read()
m = re.search(r'^(  postgres-exporter:\n)', s, re.M)
if not m:
    print('  сервис postgres-exporter не найден в compose'); sys.exit(0)
ins = m.group(1) + '    command:\n    - --collector.postmaster\n'
s = s[:m.start()] + ins + s[m.end():]
open(p, 'w').write(s)
print('  добавлен command: --collector.postmaster')
PY
    else
      say "  [dry] добавить service.postgres-exporter.command: --collector.postmaster"
    fi
  fi
fi

# --- 5. node_exporter: systemd + textfile ---
say "== 5. node_exporter: --collector.systemd --collector.textfile.directory"
if [ -f "$NODE_DEFAULT" ]; then
  if grep -q "collector.systemd" "$NODE_DEFAULT"; then
    say "  уже включено"
  else
    if [ "$APPLY" = 1 ]; then
      mkdir -p /var/lib/node_exporter/textfile
      grep -q '^ARGS=' "$NODE_DEFAULT" \
        && sed -i 's|^ARGS="\(.*\)"|ARGS="\1 --collector.systemd --collector.textfile.directory=/var/lib/node_exporter/textfile"|' "$NODE_DEFAULT" \
        || echo 'ARGS="--collector.systemd --collector.textfile.directory=/var/lib/node_exporter/textfile"' >> "$NODE_DEFAULT"
      systemctl restart prometheus-node-exporter
    else
      say "  [dry] ARGS=... + перезапуск prometheus-node-exporter"
    fi
  fi
else
  say "  /etc/default/prometheus-node-exporter не найден — node_exporter не systemd-пакетом?"
fi

# --- 5a. nginx: приёмник для Watchdog (/ping на 8088) ---
if [ -f "$NGINX_CFG" ] && ! grep -q "8088" "$NGINX_CFG" && [ -f "$HERE/snippets/nginx_ping.conf" ]; then
  if [ "$APPLY" = 1 ]; then
    python3 - "$NGINX_CFG" "$HERE/snippets/nginx_ping.conf" <<'PYNG'
import sys
cfg, p = sys.argv[1], sys.argv[2]
s = open(cfg).read(); sn = open(p).read()
i = s.rstrip().rfind('}')
open(cfg, 'w').write(s[:i] + sn + s[i:])
PYNG
    (cd "$KCM_DIR" && docker compose -f "$COMPOSE" exec -T nginx nginx -s reload >/dev/null 2>&1 || true)
  else
    say "  [dry] добавить server 8088 /ping в $NGINX_CFG"
  fi
fi

# --- 5b. Alertmanager: стендовая схема маршрутизации (mailpit) ---
STAND_AM="$HERE/alertmanager.stand.yml"
say "== 5b. Alertmanager: схема маршрутизации на стенде (mailpit)"
if [ -f "$STAND_AM" ] && [ -f "$AM_CFG" ]; then
  if cmp -s "$STAND_AM" "$AM_CFG"; then
    say "  уже установлена"
  elif [ "$APPLY" = 1 ]; then
    cp -a "$STAND_AM" "$AM_CFG"
    if docker exec "$AM_CONTAINER" amtool --no-version-check check-config /etc/alertmanager/alertmanager.yml >/dev/null 2>&1; then
      say "  config ok (amtool в $AM_CONTAINER)"
      curl -fsS -X POST "$AM_URL/-/reload" >/dev/null 2>&1 && say "  reload AM ok ($AM_URL)" || {
        say "  AM reload FAILED ($AM_URL) — откат"; cp -a "$BACKUP/alertmanager.yml" "$AM_CFG"; curl -fsS -X POST "$AM_URL/-/reload" >/dev/null 2>&1 || true; }
    else
      say "  amtool FAILED — откат"; cp -a "$BACKUP/alertmanager.yml" "$AM_CFG"
    fi
  else
    say "  [dry] заменить $AM_CFG на alertmanager.stand.yml + amtool + reload"
  fi
fi

# --- 6. перечитать конфиги ---
say "== 6. reload Prometheus и перезапуск изменённых контейнеров"
if [ "$APPLY" = 1 ]; then
  docker compose -f "$COMPOSE" up -d postgres-exporter vector >/dev/null 2>&1 || \
    (cd "$KCM_DIR" && docker-compose up -d postgres-exporter vector >/dev/null 2>&1)
  (cd "$KCM_DIR" && docker compose -f "$COMPOSE" exec -T nginx nginx -s reload >/dev/null 2>&1 || true)
  sleep 3
  if curl -fsS -X POST http://127.0.0.1:9091/-/reload >/dev/null; then
    say "  reload ok"
  else
    say "  RELOAD FAILED — откат из $BACKUP"
    cp -a "$BACKUP/$(basename "$FED_CFG")" "$FED_CFG"
    [ -d "$BACKUP/rules" ] && rm -rf "$RULES_DIR" && cp -a "$BACKUP/rules" "$RULES_DIR"
    curl -fsS -X POST http://127.0.0.1:9091/-/reload >/dev/null || true
    exit 1
  fi
else
  say "  [dry] docker compose up -d postgres-exporter vector; curl -X POST :9091/-/reload"
fi

# --- 7. проверка ---
if [ "$APPLY" = 1 ]; then
  say "== 7. проверка"
  curl -s http://127.0.0.1:9091/api/v1/rules | python3 -c 'import json,sys;d=json.load(sys.stdin);print("  правил:",sum(len(g["rules"]) for g in d["data"]["groups"]),"в группах:",len(d["data"]["groups"]))'
  for q in up{job="alertmanager"} up{job="vector"} pg_postmaster_start_time_seconds node_systemd_unit_state; do
    n=$(curl -s --data-urlencode "query=$q" http://127.0.0.1:9091/api/v1/query | python3 -c 'import json,sys;print(len(json.load(sys.stdin)["data"]["result"]))')
    say "  $q -> серий: $n"
  done
  say "  (если 0 — соответствующее правило останется в «нет данных», см. REQUIRED-CONFIG.md)"
fi
say "== готово. Бэкап: $BACKUP"
