#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Расширенный сквозной прогон: максимум подсистем на одном стенде-эмуляторе.

Дополняет `rehearse_e2e.py` (тот гоняет 7 быстрых правил). Здесь поднимаются
настоящие prometheus и alertmanager, а синтетика изображает «всё сломалось
сразу»: два хоста (группировка), диск/память/CPU/load/inode/conntrack/fd/timex,
systemd, textfile, OOM, линк, пробы (доля упавших), DNS-проба, СУБД
(подключения/дедлоки), SNMP, IPMI, zVirt, Vector, Alertmanager, федерация.

Проверяется:
  * реально срабатывают (firing) все ожидаемые правила (длинные for — до 15 мин);
  * письма/вебхуки доходят по маршрутам, critical не попадает в общий ящик;
  * группировка: DiskFull по двум хостам — одно письмо, оба instance в тексте;
  * подавление: MemoryHigh←MemoryCritical, PgConnectionSaturation←Exhausted,
    ProbeFailed/Degraded←ServiceDown, ScrapeFailed←CollectorDown.

Запуск: python3 alerting/rehearse_e2e_extended.py   (~20 минут, только loopback)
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

V.SMTP_PORT = 2531
V.HOOK_PORT = 18097
V.AM_PORT = 19096

METRICS_PORT = 19101
PROM_PORT = 19091
PROM_BIN = os.environ.get("PROM_BIN") or shutil.which("prometheus") or "/usr/local/bin/prometheus"
T0 = time.time()


def node_a():
    el = time.time() - T0
    return "\n".join([
        'node_uname_info{sysname="Linux",nodename="h1"} 1',
        'node_time_seconds %f' % time.time(),
        # диск: 3% свободно на /, /data только для чтения
        'node_filesystem_avail_bytes{mountpoint="/",fstype="ext4",device="/dev/sda1"} 3221225472',
        'node_filesystem_size_bytes{mountpoint="/",fstype="ext4",device="/dev/sda1"} 107374182400',
        'node_filesystem_readonly{mountpoint="/",fstype="ext4",device="/dev/sda1"} 0',
        'node_filesystem_files_free{mountpoint="/",fstype="ext4",device="/dev/sda1"} 5000000',
        'node_filesystem_files{mountpoint="/",fstype="ext4",device="/dev/sda1"} 100000000',
        'node_filesystem_avail_bytes{mountpoint="/data",fstype="ext4",device="/dev/sdb1"} 40000000000',
        'node_filesystem_size_bytes{mountpoint="/data",fstype="ext4",device="/dev/sdb1"} 100000000000',
        'node_filesystem_readonly{mountpoint="/data",fstype="ext4",device="/dev/sdb1"} 1',
        'node_filesystem_files_free{mountpoint="/data",fstype="ext4",device="/dev/sdb1"} 50000000',
        'node_filesystem_files{mountpoint="/data",fstype="ext4",device="/dev/sdb1"} 100000000',
        # память 97%
        'node_memory_MemTotal_bytes 17179869184',
        'node_memory_MemAvailable_bytes 500000000',
        # cpu: idle почти не растёт -> загрузка ~98%
        'node_cpu_seconds_total{mode="idle",cpu="0"} %f' % (100 + el * 0.02),
        'node_cpu_seconds_total{mode="user",cpu="0"} %f' % (10 + el * 0.98),
        'node_load1 8.0', 'node_load5 8.0', 'node_load15 8.0',
        # conntrack / fd
        'node_nf_conntrack_entries 95000',
        'node_nf_conntrack_entries_limit 100000',
        'node_filefd_allocated 95000',
        'node_filefd_maximum 100000',
        # время
        'node_timex_sync_status 0',
        'node_timex_offset_seconds 0.5',
        # textfile / systemd / oom / сеть
        'node_textfile_scrape_error 1',
        'node_systemd_unit_state{name="prometheus.service",type="service",state="failed"} 1',
        'node_vmstat_oom_kill %f' % (el * 0.01 + 1),
        'node_network_info{device="eth0",operstate="down",adminstate="up"} 1',
    ]) + "\n"


def node_b():
    el = time.time() - T0
    return "\n".join([
        'node_uname_info{sysname="Linux",nodename="h2"} 1',
        'node_time_seconds %f' % time.time(),
        'node_filesystem_avail_bytes{mountpoint="/",fstype="ext4",device="/dev/sda1"} 2147483648',
        'node_filesystem_size_bytes{mountpoint="/",fstype="ext4",device="/dev/sda1"} 107374182400',
        'node_filesystem_readonly{mountpoint="/",fstype="ext4",device="/dev/sda1"} 0',
        'node_filesystem_files_free{mountpoint="/",fstype="ext4",device="/dev/sda1"} 50000000',
        'node_filesystem_files{mountpoint="/",fstype="ext4",device="/dev/sda1"} 100000000',
        'node_memory_MemTotal_bytes 17179869184',
        'node_memory_MemAvailable_bytes 8589934592',
        'node_cpu_seconds_total{mode="idle",cpu="0"} %f' % (100 + el * 0.95),
        'node_cpu_seconds_total{mode="user",cpu="0"} %f' % (10 + el * 0.05),
        'node_load1 0.4', 'node_load5 0.5', 'node_load15 0.5',
        'node_timex_sync_status 1',
        'node_timex_offset_seconds 0.0005',
        'node_textfile_scrape_error 0',
        'node_vmstat_oom_kill 0',
    ]) + "\n"


def pg():
    el = time.time() - T0
    return "\n".join([
        'pg_up 1',
        'pg_stat_database_numbackends{datname="kcm"} 96',
        'pg_settings_max_connections 100',
        'pg_stat_database_deadlocks{datname="kcm"} %f' % (10 + el * 0.05),
        'pg_stat_database_blks_hit{datname="kcm"} %f' % (1000000 + el * 1000),
        'pg_stat_database_blks_read{datname="kcm"} %f' % (1000 + el * 1),
        'pg_postmaster_start_time_seconds 1700000000',
    ]) + "\n"


def vec():
    el = time.time() - T0
    # буфер забит на 95%: Vector не успевает отдавать, события теряются
    return ('vector_buffer_size_events{component_id="sink_pg",component_type="postgres",buffer_id="sink_pg",stage="0"} 475\n'
            'vector_buffer_max_size_events{component_id="sink_pg",component_type="postgres",buffer_id="sink_pg",stage="0"} 500\n')


def amm():
    el = time.time() - T0
    return "\n".join([
        'alertmanager_cluster_members 1',
        'alertmanager_cluster_enabled 1',
        'alertmanager_notifications_failed_total %d' % int(el),
        'alertmanager_notifications_total 1000',
    ]) + "\n"


def body(path):
    if path == "/n/a":
        return node_a()
    if path == "/n/b":
        return node_b()
    if path == "/pg":
        return pg()
    if path == "/snmp":
        return "snmp_scrape_pdus_returned 0\nifOperStatus{ifIndex=\"1\"} 1\nifAdminStatus{ifIndex=\"1\"} 1\n"
    if path == "/ipmi":
        return "ipmi_up 0\nipmi_sensor_state{name=\"Temp\"} 2\n"
    if path == "/zvirt":
        return "zvirt_exporter_not_ready 1\n"
    if path == "/vector":
        return vec()
    if path == "/alertmanager":
        return amm()
    if path.startswith("/p"):
        n = path[2:]
        val = "1" if n == "4" else "0"
        return "probe_success %s\nprobe_ssl_earliest_cert_expiry %d\n" % (val, time.time() + 365 * 86400)
    if path.startswith("/dns"):
        return "probe_success 1\nprobe_dns_query_succeeded 0\n"
    return ""


class H(BaseHTTPRequestHandler):
    def do_GET(self):
        b = body(self.path.split("?", 1)[0]).encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; version=0.0.4")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def log_message(self, *a):
        pass


class Srv(socketserver.ThreadingMixIn, HTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def prom_cfg(path):
    L = ["global:", "  scrape_interval: 5s", "  scrape_timeout: 4s",
         "  evaluation_interval: 5s", "",
         "rule_files:", "  - %s/rules/*.yml" % HERE, "",
         "alerting:", "  alertmanagers:", "    - static_configs:",
         '        - targets: ["127.0.0.1:%d"]' % V.AM_PORT, "",
         "scrape_configs:"]

    def job(name, path_, inst, labels, target="127.0.0.1:%d" % METRICS_PORT):
        L.extend(["  - job_name: %s" % name, "    metrics_path: %s" % path_,
                  "    static_configs:", '      - targets: ["%s"]' % target,
                  "        labels: {%s}" % labels,
                  "    relabel_configs:", "      - target_label: instance",
                  "        replacement: %s" % inst])

    base = "site: dc1, contour: na, env: prod"
    job("node", "/n/a", "h1:9100", base)
    job("node2", "/n/b", "h2:9100", base)
    job("postgres", "/pg", "pg1:9187", base)
    job("snmp", "/snmp", "sw1:9116", base)
    job("ipmi", "/ipmi", "bmc1:9290", base)
    job("zvirt", "/zvirt", "zvirt:9190", base)
    job("vector", "/vector", "vector:9598", base)
    job("alertmanager", "/alertmanager", "am-1:9093", base)
    for i in (1, 2, 3, 4):
        job("blackbox-probe%d" % i, "/p%d" % i, "srv%d" % i,
            "site: dc1, contour: na, env: prod, service: https, desc: \"srv%d\"" % i)
    job("blackbox-dns", "/dns1", "dns1",
        "site: dc1, contour: na, env: prod, service: dns, desc: \"dns1\"")
    L.extend(["  - job_name: federate-dc1", "    metrics_path: /none",
              "    static_configs:", '      - targets: ["127.0.0.1:19999"]',
              "        labels: {site: dc1}"])
    open(path, "w").write("\n".join(L) + "\n")


def pget(p):
    with urllib.request.urlopen("http://127.0.0.1:%d%s" % (PROM_PORT, p), timeout=5) as r:
        return json.load(r)


def firing():
    out = {}
    for a in pget("/api/v1/alerts")["data"]["alerts"]:
        if a.get("state") == "firing":
            out.setdefault(a["labels"].get("alertname"), []).append(a["labels"])
    return out


def am_alerts():
    with urllib.request.urlopen("http://127.0.0.1:%d/api/v2/alerts" % V.AM_PORT, timeout=5) as r:
        return json.load(r)


def wait(cond, timeout, step=10):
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
    print("%s %-64s %s" % ("GO  " if ok else "NO-GO", name, detail), flush=True)


def main():
    tmp = tempfile.mkdtemp(prefix="kcm-e2e-x-")
    srv = Srv(("127.0.0.1", METRICS_PORT), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    st, hk = V.SmtpState(), V.HookState()
    smtp_srv = V.start_smtp(st)
    hook_srv = V.start_hook(hk)

    pc = os.path.join(tmp, "prometheus.yml")
    prom_cfg(pc)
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
           "%d" % PROM_PORT)
        go("Alertmanager поднялся", V.wait_ready(V.AM_PORT), "%d" % V.AM_PORT)

        expected = [
            "KcmWatchdog", "KcmCollectorDown",
            # хост h1 (длинные for: 10-15 мин)
            "KcmDiskFull", "KcmMemoryCritical", "KcmFilesystemReadonly", "KcmInodesLow",
            "KcmCpuHigh", "KcmLoadHigh", "KcmConntrackHigh", "KcmFileDescriptorsHigh",
            "KcmTimexNotSynced", "KcmTimexOffsetHigh", "KcmSystemdUnitFailed",
            "KcmTextfileScrapeError", "KcmOomKilled", "KcmHostNetworkDown",
            # платформа
            "KcmAlertmanagerClusterDegraded", "KcmAlertmanagerNotificationsFailing",
            "KcmVectorBufferSaturated",
            # СУБД
            "KcmPgConnectionExhausted", "KcmPgDeadlocks",
            # железо/виртуализация
            "KcmSnmpNoPdus", "KcmIpmiUnreachable", "KcmIpmiSensorCritical",
            "KcmZvirtExporterNotReady",
            # пробы
            "KcmServiceDown", "KcmProbeFailed", "KcmDnsProbeFailed",
        ]
        print("\n— ждём до 17 минут: самые длинные for = 15m —", flush=True)
        ok = wait(lambda: all(x in firing() for x in expected), 17 * 60, 10)
        f = firing()
        missing = [x for x in expected if x not in f]
        go("все ожидаемые алерты firing (%d)" % len(expected), ok,
           ("нет: %s" % missing) if missing else "все на месте")
        print("  firing: %s" % ", ".join(sorted(f)), flush=True)

        # группировка: два хоста в одном письме KcmDiskFull
        def mails():
            return list(st.messages)

        dk = [m for m in mails() if "KcmDiskFull" in m["data"]]
        grouped = any(("h1:9100" in m["data"] and "h2:9100" in m["data"]) for m in dk)
        go("группировка: DiskFull по h1 и h2 — одно письмо с двумя instance", grouped,
           "писем DiskFull: %d" % len(dk))

        def has(to, nm, resolved=False):
            for m in mails():
                if to in m["rcpt"] and nm in m["data"]:
                    is_res = bool(re.search(r"Status: *resolved|\[RESOLVED\]", m["data"], re.I))
                    if is_res == resolved:
                        return True
            return False

        cr = ["KcmDiskFull", "KcmMemoryCritical", "KcmSystemdUnitFailed", "KcmPgConnectionExhausted",
              "KcmCollectorDown", "KcmIpmiSensorCritical", "KcmAlertmanagerNotificationsFailing"]
        wr = ["KcmFilesystemReadonly", "KcmCpuHigh", "KcmLoadHigh", "KcmInodesLow",
              "KcmTimexNotSynced", "KcmSnmpNoPdus", "KcmZvirtExporterNotReady",
              "KcmDnsProbeFailed", "KcmVectorBufferSaturated", "KcmAlertmanagerClusterDegraded"]
        wait(lambda: all(has("oncall@polysys.cbr.loc", x) for x in cr) and
             all(has("monitoring@polysys.cbr.loc", x) for x in wr), 120, 5)
        go("critical → oncall (7 правил)", all(has("oncall@polysys.cbr.loc", x) for x in cr),
           str([x for x in cr if not has("oncall@polysys.cbr.loc", x)]))
        go("warning → monitoring (10 правил)", all(has("monitoring@polysys.cbr.loc", x) for x in wr),
           str([x for x in wr if not has("monitoring@polysys.cbr.loc", x)]))
        go("critical не попал в общий ящик",
           not any(("KcmDiskFull" in m["data"] or "KcmPgConnectionExhausted" in m["data"])
                   for m in mails() if "monitoring@polysys.cbr.loc" in m["rcpt"]), "")
        go("Watchdog → webhook", any("KcmWatchdog" in c["body"] for c in hk.calls),
           "%d вызовов" % len(hk.calls))

        # подавление (inhibitedBy — fingerprint'ы, переводим в имена)
        def inhibited_by(target):
            al = am_alerts()
            names = {a.get("fingerprint"): a["labels"].get("alertname") for a in al}
            for a in al:
                if a["labels"].get("alertname") == target:
                    ids = a.get("status", {}).get("inhibitedBy", []) or []
                    return [names.get(i, i) for i in ids], True
            return [], False

        for tgt, src in [("KcmMemoryHigh", "KcmMemoryCritical"),
                         ("KcmPgConnectionSaturation", "KcmPgConnectionExhausted"),
                         ("KcmScrapeFailed", "KcmCollectorDown"),
                         ("KcmProbeFailed", "KcmServiceDown"),
                         ("KcmServiceDegraded", "KcmServiceDown")]:
            inh, found = inhibited_by(tgt)
            go("%s подавлен %s" % (tgt, src), found and src in inh, "inhibitedBy=%s" % inh)

        inh, found = inhibited_by("KcmCollectorDown")
        go("KcmCollectorDown не подавлен", found and not inh, "inhibitedBy=%s" % inh)

        print("\n  писем: %d, webhook: %d" % (len(mails()), len(hk.calls)))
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
