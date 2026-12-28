#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Сквозной прогон алертов: правила → Prometheus → Alertmanager → письма.

Это не юнит-тест (`promtool test rules`), а «репетиция вживую» на настоящих
бинарниках и настоящих файлах правил из `alerting/rules/`. Всё только на
loopback, внешние адреса не используются.

Что поднимается:
  * HTTP-экспортёр с синтетическими метриками (проблемный хост h1 + СУБД + прочие);
  * prometheus (локальный бинарник) с rule_files = alerting/rules/*.yml;
  * SMTP-приёмник и webhook-приёмник (из verify_email_local.py);
  * alertmanager 0.35.1 с конфигом из alertmanager.test.yml.

Что проверяется:
  1. Prometheus загрузил 8 групп, 69 правил, health ok, без lastError;
  2. через ~6 минут реально срабатывают (firing) правила разных подсистем:
     KcmDiskFull (critical), KcmMemoryCritical (critical), KcmFilesystemReadonly
     (warning), KcmPgDown (critical), KcmCollectorDown (critical),
     KcmScrapeFailed (warning), KcmWatchdog;
  3. письма пришли тем, кому положено: critical → oncall@, warning → monitoring@,
     Watchdog → webhook; Watchdog письмом не ушёл;
  4. через ~10 минут KcmDiskAlmostFull подавлен KcmDiskFull (inhibitedBy),
     письма по нему нет;
  5. после «лечения» метрик приходит resolved-письмо (send_resolved).

Запуск: python3 alerting/rehearse_e2e.py
Переменные: PROM_BIN, AM_BIN, AMTOOL (или PATH).
"""
import json
import os
import re
import shutil
import socketserver
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import verify_email_local as V  # noqa: E402

# свои порты, чтобы не пересечься с verify_email_local.py
V.SMTP_PORT = 2530
V.HOOK_PORT = 18098
V.AM_PORT = 19095

METRICS_PORT = 19100
PROM_PORT = 19090
PROM_BIN = os.environ.get("PROM_BIN") or shutil.which("prometheus") or "/usr/local/bin/prometheus"

M = {}      # метрики по путям
HEALTHY = {"on": False}
T0 = time.time()


def node_metrics():
    now = time.time()
    el = now - T0
    disk_avail = 64400000000 if HEALTHY["on"] else 3221225472   # 60% / 3%
    ro_data = 0 if HEALTHY["on"] else 1
    mem_avail = 8589934592 if HEALTHY["on"] else 500000000      # 50% / 3%
    return "\n".join([
        'node_uname_info{sysname="Linux",nodename="h1",release="6.1.0",machine="x86_64"} 1',
        'node_time_seconds %f' % now,
        'node_filesystem_avail_bytes{mountpoint="/",fstype="ext4",device="/dev/sda1"} %d' % disk_avail,
        'node_filesystem_size_bytes{mountpoint="/",fstype="ext4",device="/dev/sda1"} 107374182400',
        'node_filesystem_readonly{mountpoint="/",fstype="ext4",device="/dev/sda1"} 0',
        'node_filesystem_files_free{mountpoint="/",fstype="ext4",device="/dev/sda1"} 50000000',
        'node_filesystem_files{mountpoint="/",fstype="ext4",device="/dev/sda1"} 100000000',
        'node_filesystem_avail_bytes{mountpoint="/data",fstype="ext4",device="/dev/sdb1"} 40000000000',
        'node_filesystem_size_bytes{mountpoint="/data",fstype="ext4",device="/dev/sdb1"} 100000000000',
        'node_filesystem_readonly{mountpoint="/data",fstype="ext4",device="/dev/sdb1"} %d' % ro_data,
        'node_filesystem_files_free{mountpoint="/data",fstype="ext4",device="/dev/sdb1"} 50000000',
        'node_filesystem_files{mountpoint="/data",fstype="ext4",device="/dev/sdb1"} 100000000',
        'node_memory_MemTotal_bytes 17179869184',
        'node_memory_MemAvailable_bytes %d' % mem_avail,
        'node_memory_MemFree_bytes 300000000',
        'node_load1 0.4', 'node_load5 0.5', 'node_load15 0.5',
        'node_cpu_seconds_total{mode="idle",cpu="0"} %f' % (100 + el * 0.95),
        'node_cpu_seconds_total{mode="user",cpu="0"} %f' % (10 + el * 0.05),
        'node_timex_sync_status 1',
        'node_timex_offset_seconds 0.0005',
        'node_vmstat_oom_kill 0',
    ]) + "\n"


def metrics_body(path):
    if path == "/m/node":
        return node_metrics()
    if path == "/m/pg":
        return "pg_up 0\n"
    if path == "/m/snmp":
        return "snmp_scrape_pdus_returned 12\n"
    if path == "/m/ipmi":
        return "ipmi_up 1\n"
    if path == "/m/zvirt":
        return "zvirt_exporter_not_ready 0\n"
    if path == "/m/blackbox":
        return ("probe_success 1\n"
                "probe_ssl_earliest_cert_expiry %d\n" % (time.time() + 365 * 86400))
    if path == "/m/vector":
        return ('vector_buffer_size_events{component_id="sink0",component_type="prometheus_exporter",buffer_id="sink0",stage="0"} 0\n'
                'vector_buffer_max_size_events{component_id="sink0",component_type="prometheus_exporter",buffer_id="sink0",stage="0"} 500\n')
    if path == "/m/alertmanager":
        return "alertmanager_cluster_members 2\nalertmanager_cluster_enabled 1\nalertmanager_notifications_failed_total 0\n"
    return ""


class MHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        body = metrics_body(self.path.split("?", 1)[0]).encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; version=0.0.4")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


class ThreadedHTTPServer(socketserver.ThreadingMixIn, HTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def prom_config(path):
    jobs = [("node", "/m/node", "127.0.0.1:%d" % METRICS_PORT, True),
            ("postgres", "/m/pg", "127.0.0.1:%d" % METRICS_PORT, True),
            ("snmp", "/m/snmp", "127.0.0.1:%d" % METRICS_PORT, True),
            ("ipmi", "/m/ipmi", "127.0.0.1:%d" % METRICS_PORT, True),
            ("zvirt", "/m/zvirt", "127.0.0.1:%d" % METRICS_PORT, True),
            ("blackbox-http", "/m/blackbox", "127.0.0.1:%d" % METRICS_PORT, True),
            ("vector", "/m/vector", "127.0.0.1:%d" % METRICS_PORT, True),
            ("alertmanager", "/m/alertmanager", "127.0.0.1:%d" % METRICS_PORT, True),
            ("federate-dc1", "/m/none", "127.0.0.1:19999", False)]   # заведомо мёртвая цель
    lines = ["global:", "  scrape_interval: 5s", "  scrape_timeout: 4s",
             "  evaluation_interval: 5s", "",
             "rule_files:", "  - %s/rules/*.yml" % HERE, "",
             "alerting:", "  alertmanagers:",
             "    - static_configs:", '        - targets: ["127.0.0.1:%d"]' % V.AM_PORT,
             "", "scrape_configs:"]
    for name, mp, tgt, labels in jobs:
        lines += ["  - job_name: %s" % name, "    metrics_path: %s" % mp,
                  "    static_configs:",
                  '      - targets: ["%s"]' % tgt]
        if labels:
            lines += ["        labels: {site: dc1, contour: na, env: prod}"]
        else:
            lines += ["        labels: {site: dc1}"]
    open(path, "w").write("\n".join(lines) + "\n")


def prom_get(path):
    with urllib.request.urlopen("http://127.0.0.1:%d%s" % (PROM_PORT, path), timeout=5) as r:
        return json.load(r)


def prom_alerts():
    d = prom_get("/api/v1/alerts")
    out = {}
    for a in d.get("data", {}).get("alerts", []):
        if a.get("state") == "firing":
            out.setdefault(a["labels"].get("alertname"), []).append(a["labels"])
    return out


def am_alerts():
    with urllib.request.urlopen("http://127.0.0.1:%d/api/v2/alerts" % V.AM_PORT, timeout=5) as r:
        return json.load(r)


def wait(cond, timeout, step=5):
    end = time.time() + timeout
    while time.time() < end:
        try:
            if cond():
                return True
        except Exception:
            pass
        time.sleep(step)
    return False


results = []


def go(name, ok, detail=""):
    results.append(ok)
    print("%s %-62s %s" % ("GO  " if ok else "NO-GO", name, detail), flush=True)


def main():
    tmp = tempfile.mkdtemp(prefix="kcm-e2e-")
    srv = ThreadedHTTPServer(("127.0.0.1", METRICS_PORT), MHandler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    st, hk = V.SmtpState(), V.HookState()
    smtp_srv = V.start_smtp(st)
    hook_srv = V.start_hook(hk)

    pc = os.path.join(tmp, "prometheus.yml")
    prom_config(pc)
    ac = V.am_config(tmp, V.SMTP_PORT)

    prom = subprocess.Popen([PROM_BIN, "--config.file", pc, "--storage.tsdb.path",
                             os.path.join(tmp, "tsdb"),
                             "--web.listen-address", "127.0.0.1:%d" % PROM_PORT],
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    am = subprocess.Popen([V.AM_BIN, "--config.file", ac, "--storage.path",
                           os.path.join(tmp, "amdata"),
                           "--web.listen-address", "127.0.0.1:%d" % V.AM_PORT,
                           "--cluster.listen-address", "", "--log.level", "warn"],
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    try:
        go("Prometheus поднялся", wait(lambda: urllib.request.urlopen(
            "http://127.0.0.1:%d/-/ready" % PROM_PORT, timeout=1).status == 200, 60, 2),
            "127.0.0.1:%d" % PROM_PORT)
        go("Alertmanager поднялся", V.wait_ready(V.AM_PORT), "127.0.0.1:%d" % V.AM_PORT)

        time.sleep(6)
        r = prom_get("/api/v1/rules")["data"]["groups"]
        kcm = [g for g in r if g["name"].startswith("kcm")]
        n = sum(len(g["rules"]) for g in kcm)
        bad = [(g["name"], x.get("name"), x.get("lastError"))
               for g in kcm for x in g["rules"] if x.get("lastError")]
        go("правила загружены: 8 групп / 69 правил (7 файлов)",
           len(kcm) == 8 and n == 69, "групп %d, правил %d" % (len(kcm), n))
        go("ни одной ошибки вычисления (lastError пуст)", not bad,
           str(bad[:3]) if bad else "0 ошибок")

        print("\n— ждём срабатывания правил (for 2m/5m) —", flush=True)
        t_fire = time.time() + 7 * 60
        expected = ["KcmDiskFull", "KcmMemoryCritical", "KcmFilesystemReadonly",
                    "KcmPgDown", "KcmCollectorDown", "KcmScrapeFailed", "KcmWatchdog"]
        ok = wait(lambda: all(x in prom_alerts() for x in expected), t_fire - time.time(), 10)
        firing = prom_alerts()
        missing = [x for x in expected if x not in firing]
        go("Prometheus: все ожидаемые алерты firing", ok, "нет: %s" % missing if missing else "")
        print("  firing:", ", ".join(sorted(firing)), flush=True)

        def mails():
            return list(st.messages)

        def has(to, name, resolved=False):
            for m in mails():
                if to in m["rcpt"] and name in m["data"]:
                    is_res = bool(re.search(r"Status: *resolved|\[RESOLVED\]", m["data"], re.I))
                    if is_res == resolved:
                        return True
            return False

        deadline = time.time() + 90
        wait(lambda: all(has(to, nm) for to, nm in [
            ("oncall@polysys.cbr.loc", "KcmDiskFull"),
            ("oncall@polysys.cbr.loc", "KcmMemoryCritical"),
            ("oncall@polysys.cbr.loc", "KcmPgDown"),
            ("oncall@polysys.cbr.loc", "KcmCollectorDown"),
            ("monitoring@polysys.cbr.loc", "KcmFilesystemReadonly"),
        ]), max(5, deadline - time.time()), 3)

        go("critical → oncall: DiskFull / MemoryCritical / PgDown / CollectorDown",
           all(has("oncall@polysys.cbr.loc", x) for x in
               ["KcmDiskFull", "KcmMemoryCritical", "KcmPgDown", "KcmCollectorDown"]), "")
        go("warning → monitoring: FilesystemReadonly",
           has("monitoring@polysys.cbr.loc", "KcmFilesystemReadonly"), "")
        go("critical не ушёл в общий ящик",
           not any("KcmDiskFull" in m["data"] or "KcmPgDown" in m["data"]
                   for m in mails() if "monitoring@polysys.cbr.loc" in m["rcpt"]), "")
        go("Watchdog → webhook", any("KcmWatchdog" in c["body"] for c in hk.calls),
           "вызовов: %d" % len(hk.calls))
        go("Watchdog не ушёл письмом",
           not any("KcmWatchdog" in m["data"] for m in mails()), "")

        print("\n— ждём 10 минут: проверяем подавление (inhibition) —", flush=True)
        wait(lambda: "KcmDiskAlmostFull" in prom_alerts(), 5 * 60, 10)
        time.sleep(60)

        def inhibited_by(target):
            """Имена алертов, которые подавляют target (inhibitedBy — это fingerprint'ы)."""
            alerts = am_alerts()
            names = {a.get("fingerprint"): a["labels"].get("alertname") for a in alerts}
            for a in alerts:
                if a["labels"].get("alertname") == target:
                    ids = a.get("status", {}).get("inhibitedBy", []) or []
                    return [names.get(i, i) for i in ids], True
            return [], False

        inh, found = inhibited_by("KcmDiskAlmostFull")
        go("KcmDiskFull подавляет KcmDiskAlmostFull", found and "KcmDiskFull" in inh,
           "inhibitedBy=%s" % inh)
        go("письма по KcmDiskAlmostFull нет",
           not any("KcmDiskAlmostFull" in m["data"] for m in mails()), "")

        inh, found = inhibited_by("KcmMemoryHigh")
        go("KcmMemoryCritical подавляет KcmMemoryHigh", found and "KcmMemoryCritical" in inh,
           "inhibitedBy=%s" % inh)
        go("письма по KcmMemoryHigh нет",
           not any("KcmMemoryHigh" in m["data"] for m in mails()), "")

        inh, found = inhibited_by("KcmCollectorDown")
        go("KcmCollectorDown НЕ подавлен (критическое не гасим предупреждением)",
           found and not inh, "inhibitedBy=%s" % inh)

        print("\n— «лечим» метрики, ждём resolved —", flush=True)
        HEALTHY["on"] = True
        wait(lambda: has("oncall@polysys.cbr.loc", "KcmDiskFull", resolved=True), 120, 5)
        go("resolved-письмо по KcmDiskFull (oncall)",
           has("oncall@polysys.cbr.loc", "KcmDiskFull", resolved=True), "")
        go("resolved-письмо по KcmFilesystemReadonly (monitoring)",
           has("monitoring@polysys.cbr.loc", "KcmFilesystemReadonly", resolved=True), "")

        print("\n  писем: %d, webhook: %d" % (len(mails()), len(hk.calls)))
        for m in mails():
            mm = re.search(r"^Subject: (.*)$", m["data"], re.M)
            print("   → %s | %s" % (", ".join(m["rcpt"]), mm.group(1) if mm else ""))
    finally:
        for p in (prom, am):
            p.terminate()
            try:
                p.wait(5)
            except Exception:
                p.kill()
        smtp_srv.shutdown()
        hook_srv.shutdown()
        srv.shutdown()
        shutil.rmtree(tmp, ignore_errors=True)

    print("\nитог: %d из %d проверок GO" % (sum(1 for x in results if x), len(results)))
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
