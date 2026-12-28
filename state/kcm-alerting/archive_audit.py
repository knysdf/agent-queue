#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Сверка чужого архива правил Prometheus с нашим стеком.

Зачем: у заказчика может быть несколько архивов (правила из почты, из репозитория,
старые выгрузки). Скрипт отвечает на один вопрос машинно: какие правила архива
вообще выражаются на метриках, которые есть в нашем стеке/проекте, а какие
требуют экспортёров, которых у нас нет.

Запуск:
    python3 alerting/archive_audit.py <файл или каталог> [ещё ...]

Выход: сводка по группам, список «переносимых» правил, список отсутствующих метрик.
Код возврата 0 всегда (это отчёт, не гейт).
"""
import glob
import os
import re
import sys
import collections

try:
    import yaml
except ImportError:
    print("нужен PyYAML")
    sys.exit(2)

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

PROMQL_KW = set("""sum count avg min max by without on ignoring group_left group_right
rate irate increase absent_over_time predict_linear time and or unless bool offset
changes resets histogram_quantile label_replace vector topk bottomk clamp_max clamp_min
round abs ceil floor delta idelta deriv holt_winters avg_over_time max_over_time
min_over_time sum_over_time count_over_time quantile_over_time stddev scalar absent
day_of_week hour minute last_over_time sort sort_desc label_join label_set
label_keep label_drop present_over_time quantile""".split())

METRIC_RE = re.compile(r"\b[a-zA-Z_][a-zA-Z0-9_]*\b")


def metrics_of(expr: str):
    ms = set()
    for m in METRIC_RE.findall(expr or ""):
        if m in PROMQL_KW or m.isdigit():
            continue
        if "_" in m or m in ("up",):
            ms.add(m)
    return ms


def our_metrics():
    """Метрики, которые встречаются в наших правилах и дашбордах."""
    out = set()
    for f in glob.glob(os.path.join(ROOT, "alerting", "rules", "kcm-*.yml")):
        for g in yaml.safe_load(open(f, encoding="utf-8"))["groups"]:
            for r in g["rules"]:
                out |= metrics_of(str(r.get("expr", "")))
    for f in (glob.glob(os.path.join(ROOT, "configs/grafana/provisioning/dashboards/*.json")) +
              glob.glob(os.path.join(ROOT, "dashboards/KCM-1/*.json"))):
        out |= metrics_of(open(f, encoding="utf-8").read())
    return out


def collect(paths):
    files = []
    for p in paths:
        if os.path.isdir(p):
            for ext in ("*.yml", "*.yaml", "*.json"):
                files += glob.glob(os.path.join(p, "**", ext), recursive=True)
        else:
            files.append(p)
    rules = []
    for f in files:
        try:
            d = yaml.safe_load(open(f, encoding="utf-8"))
        except Exception:
            continue
        if not isinstance(d, dict) or "groups" not in d:
            continue
        for g in d.get("groups") or []:
            for r in g.get("rules", []) or []:
                if "alert" not in r and "record" not in r:
                    continue
                rules.append((os.path.basename(f), g.get("name", "?"),
                              r.get("alert") or r.get("record"), str(r.get("expr", ""))))
    return rules


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 0
    ours = our_metrics()
    rules = collect(argv[1:])
    by_group = collections.defaultdict(lambda: [0, 0])
    portable, blocked = [], []
    missing = collections.Counter()
    for f, g, name, expr in rules:
        ms = metrics_of(expr)
        by_group[g][0] += 1
        if ms and ms <= ours:
            by_group[g][1] += 1
            portable.append((g, name, sorted(ms)))
        else:
            blocked.append((g, name, sorted(ms)))
            missing.update(ms - ours)

    print("== архив: %d правил, %d групп, метрик в выражениях: %d" % (
        len(rules), len(by_group), len({m for _, _, _, e in rules for m in metrics_of(e)})))
    print("== ложится на метрики нашего стека: %d правил" % len(portable))
    for g, (tot, ok) in sorted(by_group.items(), key=lambda x: -x[1][0]):
        print("   %-26s %3d  переносимо: %d" % (g[:26], tot, ok))
    print("\n== не переносится: %d правил; чего не хватает (топ-25 метрик)" % len(blocked))
    for m, c in missing.most_common(25):
        print("   %3d  %s" % (c, m))
    print("\n== переносимые правила")
    for g, name, ms in portable:
        print("   %-24s %-32s %s" % (g[:24], str(name)[:32], ",".join(ms)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
