#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""NBU 新增备份策略：读清单 CSV，生成可直接粘贴执行的分段命令清单。

设计约束（用户明确要求）：产物是纯命令行清单，不含变量、函数、set -euo pipefail。
校验在脚本内完成，命令本身保持最简，便于人工逐条核对与复制。

用法：
  python3 gen_deploy_commands.py --csv 清单.csv --out 部署命令.sh
  python3 gen_deploy_commands.py --csv 清单.csv --template TPL --old-client OLD --out x.sh
  python3 gen_deploy_commands.py --csv 清单.csv --check          # 只校验不产出

仅依赖标准库。xlsx 输入需本机有 openpyxl，否则先转 CSV。
"""
import argparse
import csv
import ipaddress
import re
import sys
from pathlib import Path

# ---------- 字段别名：兼容中英文表头 ----------
ALIASES = {
    "system":    ["系统编码", "系统", "system", "system_code"],
    "system_desc": ["所属系统", "系统名称", "description"],
    "asset":     ["资产编号", "资产", "asset", "ci"],
    "ip":        ["IP地址", "IP", "ip", "ipaddr", "ip_address"],
    "policy":    ["新策略名称", "策略名称", "策略名", "policy", "new_policy"],
    "template":  ["模板策略名", "模板策略名称", "模板", "template", "src_policy"],
    "old_client": ["旧客户端名", "旧客户端", "old_client", "src_client"],
}

# NetBackup 策略名允许字符：字母数字与 + - _ .
NAME_RE = re.compile(r"^[0-9A-Za-z+_.-]+$")
ASSET_RE = re.compile(r"^[0-9A-Za-z][0-9A-Za-z_-]*$")
MAX_NAME_LEN = 128          # 官方上限很宽；超过此长度多为命名失控，给出提醒


def _norm(k):
    return re.sub(r"\s+", "", str(k or "")).lower()


def build_field_map(headers):
    """表头 -> 标准字段名；同名冲突时以先出现者为准。"""
    m = {}
    for h in headers:
        n = _norm(h)
        for std, names in ALIASES.items():
            if std in m:
                continue
            if n in [_norm(x) for x in names]:
                m[std] = h
                break
    return m


def read_rows(path: Path):
    """读 CSV/TSV；xlsx 走 openpyxl（若可用）。返回 (rows, 缺失字段列表)。"""
    suffix = path.suffix.lower()
    if suffix in (".xlsx", ".xlsm"):
        try:
            import openpyxl
        except ImportError:
            sys.exit("ERROR: 读取 xlsx 需要 openpyxl，请先另存为 CSV 后重试")
        wb = openpyxl.load_workbook(path, data_only=True)
        ws = wb.worksheets[0]
        it = ws.iter_rows(values_only=True)
        try:
            headers = [str(c) if c is not None else "" for c in next(it)]
        except StopIteration:
            sys.exit("ERROR: 表格为空")
        rows = [dict(zip(headers, ["" if c is None else str(c).strip() for c in r])) for r in it]
    else:
        raw = path.read_text(encoding="utf-8-sig")
        delim = "\t" if raw.count("\t") > raw.count(",") else ","
        rows = list(csv.DictReader(raw.splitlines(), delimiter=delim))

    rows = [r for r in rows if any(str(v or "").strip() for v in r.values())]
    if not rows:
        sys.exit("ERROR: 清单没有数据行")
    fm = build_field_map(list(rows[0].keys()))
    return rows, fm


def pick(row, fm, key, default=""):
    col = fm.get(key)
    return str(row.get(col, "") or "").strip() if col else default


def parse_policy_name(name):
    """新策略名 A_<系统编码>_<资产编号>_<IP>_<类型>  ->  dict；无法解析返回 None"""
    p = name.split("_")
    if len(p) < 5:
        return None
    return {"prefix": p[0], "system": p[1], "asset": p[2], "ip": p[3], "kind": "_".join(p[4:])}


def parse_template_name(name):
    """模板策略名 <系统编码>_<IP>_<资产编号>_<类型>  ->  dict；无法解析返回 None

    注意：模板与新建策略的字段顺序不同（模板无 A_ 前缀、IP 在资产编号之前），
    不能复用 parse_policy_name，否则类型后缀会被截成 file_full。
    """
    p = name.split("_")
    if len(p) < 4:
        return None
    try:
        ipaddress.IPv4Address(p[1])
    except ValueError:
        return None
    return {"system": p[0], "ip": p[1], "asset": p[2], "kind": "_".join(p[3:])}


def validate(items):
    """返回 (errors, warnings)。errors 非空则不产出任何命令。"""
    errors, warnings = [], []

    for i, it in enumerate(items, 1):
        tag = f"第{i}行 {it['asset'] or '(无资产编号)'}"
        for f, label in (("system", "系统编码"), ("asset", "资产编号"),
                         ("ip", "IP地址"), ("policy", "新策略名称"),
                         ("template", "模板策略名"), ("old_client", "旧客户端名")):
            if not it[f]:
                errors.append(f"{tag}: 缺 {label}")

        if it["ip"]:
            try:
                ipaddress.IPv4Address(it["ip"])
            except ValueError:
                errors.append(f"{tag}: IP 非法 -> {it['ip']}")

        if it["asset"] and not ASSET_RE.match(it["asset"]):
            errors.append(f"{tag}: 资产编号含非法字符 -> {it['asset']}")

        p = it["policy"]
        if p:
            if not NAME_RE.match(p):
                errors.append(f"{tag}: 策略名含非法字符（仅允许 字母数字 + _ . -）-> {p}")
            if p.startswith("-"):
                errors.append(f"{tag}: 策略名不能以 - 开头 -> {p}")
            if len(p) > MAX_NAME_LEN:
                warnings.append(f"{tag}: 策略名长度 {len(p)} 超过 {MAX_NAME_LEN}，建议精简")
            parsed = parse_policy_name(p)
            if parsed is None:
                warnings.append(f"{tag}: 策略名不符合 A_系统_资产_IP_类型 结构，跳过自洽校验 -> {p}")
            else:
                if it["asset"] and parsed["asset"] != it["asset"]:
                    errors.append(f"{tag}: 策略名内资产编号({parsed['asset']}) 与清单({it['asset']}) 不一致")
                if it["ip"] and parsed["ip"] != it["ip"]:
                    errors.append(f"{tag}: 策略名内 IP({parsed['ip']}) 与清单({it['ip']}) 不一致")
                if it["system"] and parsed["system"] != it["system"]:
                    errors.append(f"{tag}: 策略名内系统编码({parsed['system']}) 与清单({it['system']}) 不一致")

        # 注意：模板内客户端与本条资产编号本就应当不同（rename 的目的就是改掉它），不做告警。
        if it["new_client"] == it["old_client"]:
            errors.append(f"{tag}: 新客户端与旧客户端同名，无需 rename -> {it['new_client']}")

    # 类型后缀差异按组汇总，避免逐行刷屏（真实场景常见：用 aps_* 模板建 lan_* 策略）
    kind_pairs = {}
    for it in items:
        tp = parse_template_name(it["template"]) if it["template"] else None
        pp = parse_policy_name(it["policy"]) if it["policy"] else None
        if tp and pp and tp["kind"] != pp["kind"]:
            kind_pairs.setdefault((pp["kind"], tp["kind"]), 0)
            kind_pairs[(pp["kind"], tp["kind"])] += 1
    for (pk, tk), n in kind_pairs.items():
        warnings.append(
            f"{n} 条策略的类型后缀({pk}) 与模板({tk}) 不一致 —— policy type 建后不可改，"
            f"若模板类型与目标不符（例如用文件策略建数据库策略），建出的策略能创建但跑不了备份。"
            f"确认模板 type 后再执行；不同类型须换模板")

    for key, label in (("policy", "策略名"), ("asset", "资产编号"),
                       ("ip", "IP地址"), ("new_client", "新客户端名")):
        seen = {}
        for i, it in enumerate(items, 1):
            v = it[key]
            if not v:
                continue
            if v in seen:
                errors.append(f"{label}重复：第{seen[v]}行与第{i}行均为 {v}")
            else:
                seen[v] = i
    return errors, warnings


def render(items, with_backup=True, reason=""):
    """生成纯命令清单。不做任何 shell 封装。"""
    L = []
    L.append("# NBU 新增备份策略 · 部署命令")
    L.append("# 环境：NetBackup master server，root 执行（bpbackup -i 亦须 master 管理员）")
    L.append(f"# 规模：{len(items)} 台客户端 / {len(items)} 条策略")
    L.append("")

    # (1) hosts
    L.append("# ============================================================")
    L.append("# (1) hosts 写入")
    L.append("# ============================================================")
    L.append("cp -p /etc/hosts /etc/hosts.bak.$(date +%Y%m%d_%H%M%S)")
    L.append("cat >> /etc/hosts <<'EOF'")
    w = max((len(it["ip"]) for it in items), default=11)
    for it in items:
        L.append(f"{it['ip']:<{w}}  {it['new_client']}")
    L.append("EOF")
    L.append("")

    # (2) bppolicynew
    L.append("# ============================================================")
    L.append("# (2) 复制策略")
    L.append("# ============================================================")
    wp = max(len(it["policy"]) for it in items)
    wt = max(len(it["template"]) for it in items)
    reason_arg = f" -reason \"{reason}\"" if reason else ""
    for it in items:
        L.append(f"bppolicynew  {it['policy']:<{wp}}  -sameas {it['template']:<{wt}}{reason_arg}")
    L.append("")

    # (3) bpplclients -rename
    L.append("# ============================================================")
    L.append("# (3) 更新客户端")
    L.append("# ============================================================")
    wo = max(len(it["old_client"]) for it in items)
    for it in items:
        L.append(f"bpplclients {it['policy']:<{wp}}  -rename {it['old_client']:<{wo}}  {it['new_client']}{reason_arg}")
    L.append("")

    # (4) bpbackup
    if with_backup:
        L.append("# ============================================================")
        L.append("# (4) 发起备份策略测试（提交即返回，结果看 (5)）")
        L.append("# ============================================================")
        for it in items:
            L.append(f"bpbackup -i -p  {it['policy']}")
        L.append("")

    # (5) 核对
    L.append("# ============================================================")
    L.append("# (5) 核对：策略是否建出来 + 备份作业结果")
    L.append("# ============================================================")
    prefix = items[0]["policy"].split("_")[0] if items[0]["policy"] else "A"
    systems = []
    for it in items:
        p = parse_policy_name(it["policy"])
        if p and p["system"] and p["system"] not in systems:
            systems.append(p["system"])
    pattern = f"{prefix}_({'|'.join(systems)})_" if systems else f"{prefix}_"
    L.append(f"bpplinfo -L | grep -E '{pattern}' || echo \"注意：未匹配到新策略名，请手工核对\"")
    L.append("bpdbjobs -most_columns | head -20")
    L.append("bperror -backstat -hoursago 1")
    return "\n".join(L) + "\n"


def main():
    ap = argparse.ArgumentParser(description="NBU 新增备份策略命令生成器")
    ap.add_argument("--csv", required=True, help="清单文件（csv/tsv/xlsx）")
    ap.add_argument("--out", help="输出命令文件；省略则打印到 stdout")
    ap.add_argument("--template", help="统一模板策略名（覆盖清单中的模板列）")
    ap.add_argument("--old-client", help="统一旧客户端名（覆盖清单中的旧客户端列）")
    ap.add_argument("--kind", help="清单缺策略名时按 A_系统_资产_IP_<kind> 自动生成")
    ap.add_argument("--reason", default="", help="给 bppolicynew/bpplclients 附加 -reason 文本")
    ap.add_argument("--no-backup", action="store_true", help="不生成 (4) 备份测试段")
    ap.add_argument("--check", action="store_true", help="只校验，不产出命令")
    ap.add_argument("--no-consistency", action="store_true", help="关闭策略名与清单的自洽校验")
    a = ap.parse_args()

    path = Path(a.csv)
    if not path.exists():
        sys.exit(f"ERROR: 找不到清单文件 {path}")
    rows, fm = read_rows(path)
    for need in ("asset", "ip"):
        if need not in fm:
            sys.exit(f"ERROR: 清单缺少必需列：{'资产编号' if need=='asset' else 'IP地址'}（识别到的表头：{list(rows[0].keys())}）")

    items = []
    for r in rows:
        asset = pick(r, fm, "asset")
        ip = pick(r, fm, "ip")
        system = pick(r, fm, "system")
        policy = pick(r, fm, "policy")
        if not policy and a.kind and system and asset and ip:
            policy = f"A_{system}_{asset}_{ip}_{a.kind}"
        items.append({
            "system": system,
            "system_desc": pick(r, fm, "system_desc"),
            "asset": asset,
            "ip": ip,
            "policy": policy,
            "template": a.template or pick(r, fm, "template"),
            "old_client": a.old_client or pick(r, fm, "old_client"),
            "new_client": asset,
        })

    if a.no_consistency:
        for it in items:
            it["policy"] = it["policy"] or ""

    errors, warnings = validate(items)
    for w in warnings:
        print(f"WARN  {w}", file=sys.stderr)
    if errors:
        for e in errors:
            print(f"ERROR {e}", file=sys.stderr)
        sys.exit(1)

    if a.check:
        print(f"校验通过：{len(items)} 行，{len(warnings)} 条提醒。未产出命令。")
        return

    text = render(items, with_backup=not a.no_backup, reason=a.reason)
    if a.out:
        Path(a.out).write_text(text, encoding="utf-8")
        print(f"已生成 {a.out}：{len(items)} 行清单 -> {len(items)} 条策略，{len(text.splitlines())} 行命令")
    else:
        print(text, end="")


if __name__ == "__main__":
    main()
