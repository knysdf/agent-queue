#!/usr/bin/env bash
# check_stand_after_deploy.sh — приёмка стенда ПОСЛЕ выкладки правил. Только чтение.
#
# Запуск на mon1:  bash alerting/check_stand_after_deploy.sh
# Печатает GO/NO-GO по каждому пункту и итог. Ничего не меняет и не перезапускает.
#
# Переменные (можно переопределить):
#   PROM=http://127.0.0.1:9090        Prometheus федерации (dc1-fed)
#   AM=http://127.0.0.1:9093          Alertmanager
#   GRAF=http://127.0.0.1:3000        Grafana
#   GRAF_USER=admin GRAF_PASS=admin   логин Grafana (или GRAF_TOKEN)
#   EXP_RULES=68 EXP_GROUPS=8         ожидаемые правила/группы
#   ZVIRT_METRICS=http://127.0.0.1:9190/metrics
set -u

PROM="${PROM:-http://127.0.0.1:9090}"
AM="${AM:-http://127.0.0.1:9093}"
GRAF="${GRAF:-http://127.0.0.1:3000}"
GRAF_USER="${GRAF_USER:-admin}"
GRAF_PASS="${GRAF_PASS:-admin}"
EXP_RULES="${EXP_RULES:-68}"
EXP_GROUPS="${EXP_GROUPS:-8}"
ZVIRT_METRICS="${ZVIRT_METRICS:-http://127.0.0.1:9190/metrics}"

GO=0; NOGO=0
go()   { echo "GO    $1 ${2:-}"; GO=$((GO+1)); }
nogo() { echo "NO-GO $1 ${2:-}"; NOGO=$((NOGO+1)); }

q() {  # q <promql> -> число серий
  curl -fsS -m 10 --data-urlencode "query=$1" "$PROM/api/v1/query" 2>/dev/null \
    | python3 -c 'import sys,json;print(len(json.load(sys.stdin)["data"]["result"]))' 2>/dev/null || echo -1
}

echo "== Prometheus ($PROM)"
if curl -fsS -m 5 "$PROM/-/ready" >/dev/null 2>&1; then go "Prometheus готов"; else nogo "Prometheus не отвечает"; fi

curl -fsS -m 10 "$PROM/api/v1/rules" -o /tmp/.kcm_rules.json.$$ 2>/dev/null || true
python3 - "$EXP_RULES" "$EXP_GROUPS" "/tmp/.kcm_rules.json.$$" <<'PY' >/tmp/.kcm_rules_check.$$ 2>&1
import sys, json
exp_rules, exp_groups = int(sys.argv[1]), int(sys.argv[2])
try:
    d = json.load(open(sys.argv[3]))
except Exception as e:
    print("NOGO|не разобрал /api/v1/rules: %s" % e); sys.exit()
groups = d.get("data", {}).get("groups", [])
rules = [r for g in groups for r in g.get("rules", [])]
errs = [r["name"] for r in rules if r.get("lastError")]
names = {r["name"] for r in rules}
if len(rules) == exp_rules and len(groups) == exp_groups:
    print("GO|правила загружены: %d групп / %d правил|%d/%d" % (len(groups), len(rules), len(groups), len(rules)))
else:
    print("NOGO|правила: %d групп / %d правил (ожидаем %d/%d)|%d/%d" % (len(groups), len(rules), exp_groups, exp_rules, len(groups), len(rules)))
if errs:
    print("NOGO|ошибки вычисления правил|%s" % ", ".join(errs[:5]))
else:
    print("GO|ошибок вычисления правил нет|0")
print("NAMES|" + ",".join(sorted(names)))
PY
cat /tmp/.kcm_rules_check.$$ | while IFS='|' read -r kind msg val; do
  case "$kind" in
    GO)   go "$msg" "$val" ;;
    NOGO) nogo "$msg" "$val" ;;
  esac
done
rm -f /tmp/.kcm_rules_check.$$ /tmp/.kcm_rules.json.$$

echo "== Обязательные метрики (REQUIRED-CONFIG)"
check_metric() {  # check_metric <promql> <человеческое имя>
  n=$(q "$1")
  if [ "$n" -gt 0 ] 2>/dev/null; then go "$2" "серий: $n"
  elif [ "$n" -lt 0 ] 2>/dev/null; then nogo "$2" "запрос не выполнился"
  else nogo "$2" "метрики нет (0 серий)"
  fi
}
check_metric 'up{job="alertmanager"}' 'job alertmanager (скрейп AM)'
check_metric 'up{job="vector"}' 'job vector (internal_metrics 9598)'
check_metric 'pg_postmaster_start_time_seconds' 'postgres-exporter --collector.postmaster'
check_metric 'node_systemd_unit_state' 'node_exporter --collector.systemd'
check_metric 'node_textfile_scrape_error' 'node_exporter --collector.textfile.directory'
check_metric 'alertmanager_config_last_reload_successful' 'AM reload-метрика (для KcmAlertmanagerReloadFailed)'
check_metric 'vector_buffer_size_events' 'Vector buffer-метрики (KcmVectorBufferSaturated)'

echo "== Цели (up==0)"
DOWN=$(curl -fsS -m 10 "$PROM/api/v1/query" --data-urlencode 'query=up == 0' 2>/dev/null \
  | python3 -c 'import sys,json
try:
    d=json.load(sys.stdin)["data"]["result"]
    print(", ".join("%s/%s"%(r["metric"].get("job","?"), r["metric"].get("instance","?")) for r in d) or "-")
except Exception: print("?")' 2>/dev/null || echo "?")
if [ "$DOWN" = "-" ]; then go "нет целей с up==0"
else echo "INFO  цели с up==0: $DOWN"; fi

echo "== Alertmanager ($AM)"
if curl -fsS -m 5 "$AM/-/healthy" >/dev/null 2>&1; then go "Alertmanager здоров"; else nogo "Alertmanager не отвечает"; fi
curl -fsS -m 10 "$AM/api/v2/status" -o /tmp/.kcm_am.json.$$ 2>/dev/null || true
python3 - "$GO" "/tmp/.kcm_am.json.$$" <<'PY' >/tmp/.kcm_am_check.$$ 2>&1
import sys, json
try:
    d = json.load(open(sys.argv[2]))
except Exception as e:
    print("NOGO|не разобрал /api/v2/status: %s|" % e); sys.exit()
peers = d.get("cluster", {}).get("peers", [])
if peers:
    print("GO|кластер AM: пиров %d|%d" % (len(peers), len(peers)))
else:
    print("GO|кластер AM: пиров 0 (одиночный режим)|0")
print("INFO|версия AM|%s" % d.get("versionInfo", {}).get("version", "?"))
conf = d.get("config", {}).get("original", "")
if "KcmWatchdog" in conf or "watchdog" in conf:
    print("GO|в конфиге есть маршрут watchdog|")
else:
    print("NOGO|в конфиге нет маршрута watchdog|")
PY
cat /tmp/.kcm_am_check.$$ | while IFS='|' read -r kind msg val; do
  case "$kind" in
    GO)   go "$msg" "$val" ;;
    NOGO) nogo "$msg" "$val" ;;
    INFO) echo "INFO  $msg ${val:-}" ;;
  esac
done
rm -f /tmp/.kcm_am_check.$$ /tmp/.kcm_am.json.$$

echo "== zVirt ($ZVIRT_METRICS)"
NR=$(curl -fsS -m 10 "$ZVIRT_METRICS" 2>/dev/null | grep -c 'zvirt_exporter_not_ready' || true)
if [ "${NR:-0}" -gt 0 ]; then go "метрика zvirt_exporter_not_ready есть" "строк: $NR"
else echo "INFO  метрики zvirt_exporter_not_ready нет — снять правило KcmZvirtExporterNotReady (оставить KcmScrapeFailed/KcmNoDataZvirt)"; fi

echo "== Grafana ($GRAF)"
if curl -fsS -m 5 "$GRAF/api/health" >/dev/null 2>&1; then
  go "Grafana отвечает"
  TOKEN="${GRAF_TOKEN:-}"
  if [ -z "$TOKEN" ]; then
    TOKEN=$(curl -fsS -m 10 -X POST -H 'Content-Type: application/json' \
      -d "{\"user\":\"$GRAF_USER\",\"password\":\"$GRAF_PASS\"}" "$GRAF/api/login" 2>/dev/null \
      | python3 -c 'import sys,json
try: print(json.load(sys.stdin).get("token",""))
except Exception: print("")' 2>/dev/null || true)
  fi
  if [ -n "$TOKEN" ]; then
    N=$(curl -fsS -m 10 -H "Authorization: Bearer $TOKEN" "$GRAF/api/search?type=dash-db" 2>/dev/null \
      | python3 -c 'import sys,json;print(len(json.load(sys.stdin)))' 2>/dev/null || echo -1)
    if [ "$N" -ge 10 ] 2>/dev/null; then go "дашборды загружены" "штук: $N"
    else nogo "дашбордов мало" "штук: $N (ожидаем 11+)"; fi
  else
    echo "INFO  не смог залогиниться в Grafana (GRAF_USER/GRAF_PASS/GRAF_TOKEN)"
  fi
else
  nogo "Grafana не отвечает" "$GRAF"
fi

echo "== Почта (mailpit)"
if curl -fsS -m 5 http://127.0.0.1:8025/api/v1/messages >/dev/null 2>&1; then go "mailpit отвечает (полную проверку — check_email_delivery_stand.sh)"
else echo "INFO  mailpit не отвечает — письма проверить нечем"; fi

echo "итог: GO=$GO NO-GO=$NOGO"
[ "$NOGO" = 0 ]
