#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""备份需求第一步：把工单/邮件里的「详情信息」块解析成 7 列清单 CSV。

典型的输入形态（字段间用中文分号，一个「详情信息」块 = 一台客户端）：

    所属系统：SYS-C01 示例业务系统（DEMO）；
    系统编码：：SYS-C01；
    系统担当：示例；
    详情信息： 申请类型：新增系统备份；
     资产编号：ASSET-C01；
     IP地址：203.0.113.45；
     文件目录路径：/；
     数据库类型：无；
     备份时间： 周1 (1:00) ~ 周1 (6:00) ... ；
    ；

输出：gen_deploy_commands.py 可直接消费的 7 列 CSV；可选输出一份需求明细 CSV
（OS / 目录 / 数据库 / 保存期限 / 备份窗口），供人工核对与报告使用。

策略名按 references/intake-and-naming.md 的 A_系统_资产_IP_类型 规则构造；
类型后缀默认按「有无数据库」推断，可用 --kind / --kind-file / --kind-db 覆盖。

用法：
  python3 parse_intake_text.py --text 需求.txt --out 清单.csv --detail 明细.csv
  python3 parse_intake_text.py --text 需求.txt --out 清单.csv \
      --template <模板策略名> --old-client <旧客户端名> --kind lan_file_full

仅依赖标准库。
"""
import argparse
import csv
import ipaddress
import re
import sys
from pathlib import Path

HEADERS = ["系统编码", "所属系统", "资产编号", "IP地址",
           "新策略名称", "模板策略名", "旧客户端名"]

DETAIL_HEADERS = [
    "系统编码", "所属系统", "资产编号", "IP地址", "主机", "资产名称", "申请类型",
    "操作系统系列", "操作系统版本", "操作补丁版本",
    "os目录路径", "os目录保存期限",
    "文件目录路径", "文件目录保存期限",
    "数据库类型", "数据库版本", "数据库路径", "数据库保存期限",
    "备份时间", "系统担当", "备注",
]

# 字段别名 -> 明细表标准列名
FIELD_MAP = {
    "资产编号": "资产编号", "资产名称": "资产名称", "主机": "主机",
    "申请类型": "申请类型",
    "操作系统系列": "操作系统系列", "操作系统版本": "操作系统版本",
    "操作补丁版本": "操作补丁版本",
    "IP地址": "IP地址", "ip地址": "IP地址",
    "os目录路径": "os目录路径", "os目录保存期限": "os目录保存期限",
    "文件目录路径": "文件目录路径", "文件目录保存期限": "文件目录保存期限",
    "数据库类型": "数据库类型", "数据库版本": "数据库版本",
    "数据库路径": "数据库路径", "数据库保存期限": "数据库保存期限",
    "备份时间": "备份时间",
}

DB_KIND = {
    "oracle": "oracle", "oracle database": "oracle",
    "postgresql": "postgresql", "postgresql database": "postgresql",
    "mysql": "mysql", "sql server": "sqlserver", "mssql": "sqlserver",
    "db2": "db2",
}

FIELD_RE = re.compile(r"([^\s：:；\n]+)\s*[：:]\s*([^；]*)")


def extract_fields(block):
    """逐段抽 key:value；同名 key 保留首次出现。兼容 '系统编码：：SYS-C01' 双冒号。"""
    out = {}
    for k, v in FIELD_RE.findall(block):
        k = k.strip()
        v = v.strip().lstrip(":：").strip()
        if k and k not in out:
            out[k] = v
    return out


def split_blocks(text):
    """返回 (全局头字段, [每个详情块的字段 dict])"""
    parts = re.split(r"详情信息\s*[：:]", text)
    head = extract_fields(parts[0]) if parts else {}
    blocks = [extract_fields(p) for p in parts[1:]]
    return head, [b for b in blocks if b]


def is_none(v):
    return not v or v.strip() in ("无", "无。", "N/A", "-", "—", "不适用")


def guess_kind(detail, kind_file, kind_db):
    """无数据库 -> 文件型；有数据库 -> 数据库型。仅作命名用，不决定 policy type。"""
    db = detail.get("数据库类型", "")
    if is_none(db):
        return kind_file
    key = db.strip().lower()
    for token, short in DB_KIND.items():
        if token in key:
            return kind_db.replace("{db}", short)
    return kind_db.replace("{db}", re.sub(r"[^0-9a-z]+", "", key) or "db")


def main():
    ap = argparse.ArgumentParser(description="备份需求文本 -> 7 列清单 CSV")
    ap.add_argument("--text", required=True, help="原始需求文本文件（utf-8）")
    ap.add_argument("--out", required=True, help="输出 7 列清单 CSV")
    ap.add_argument("--detail", help="可选：输出需求明细 CSV")
    ap.add_argument("--template", default="", help="统一模板策略名（写入第 6 列）")
    ap.add_argument("--old-client", default="", help="统一旧客户端名（写入第 7 列）")
    ap.add_argument("--kind", default="", help="统一类型后缀，覆盖自动推断")
    ap.add_argument("--kind-file", default="lan_file_full", help="无数据库时的类型后缀")
    ap.add_argument("--kind-db", default="lan_db-{db}_full", help="有数据库时的类型后缀，{db} 会替换")
    ap.add_argument("--prefix", default="A", help="策略名前缀")
    a = ap.parse_args()

    src = Path(a.text)
    if not src.exists():
        sys.exit(f"ERROR: 找不到需求文本 {src}")
    text = src.read_text(encoding="utf-8-sig")
    head, blocks = split_blocks(text)
    if not blocks:
        sys.exit("ERROR: 未找到任何「详情信息」块")

    system = head.get("系统编码", "").strip()
    system_desc = head.get("所属系统", "").strip()
    owner = head.get("系统担当", "").strip()
    note = head.get("备注", "").strip()

    rows, details, problems = [], [], []
    for i, b in enumerate(blocks, 1):
        d = {h: "" for h in DETAIL_HEADERS}
        for k, v in b.items():
            std = FIELD_MAP.get(k)
            if std and std in d:
                d[std] = v
        d.update({"系统编码": system, "所属系统": system_desc,
                  "系统担当": owner, "备注": note})
        asset, ip = d["资产编号"].strip(), d["IP地址"].strip()
        if not asset or not ip:
            problems.append(f"第{i}块缺 资产编号 或 IP地址：{b}")
            continue
        try:
            ipaddress.IPv4Address(ip)
        except ValueError:
            problems.append(f"第{i}块 IP 非法 -> {ip}")
            continue
        kind = a.kind or guess_kind(d, a.kind_file, a.kind_db)
        policy = f"{a.prefix}_{system}_{asset}_{ip}_{kind}"
        rows.append([system, system_desc, asset, ip, policy, a.template, a.old_client])
        details.append(d)

    if problems:
        for p in problems:
            print(f"ERROR {p}", file=sys.stderr)
        sys.exit(1)
    if not rows:
        sys.exit("ERROR: 未解析出任何有效客户端")
    if len({r[2] for r in rows}) != len(rows):
        sys.exit("ERROR: 资产编号重复，请人工核对原文")
    if len({r[3] for r in rows}) != len(rows):
        sys.exit("ERROR: IP地址重复，请人工核对原文")

    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(HEADERS)
        w.writerows(rows)

    if a.detail:
        dp = Path(a.detail)
        dp.parent.mkdir(parents=True, exist_ok=True)
        with dp.open("w", encoding="utf-8-sig", newline="") as f:
            w = csv.DictWriter(f, fieldnames=DETAIL_HEADERS)
            w.writeheader()
            w.writerows(details)

    kinds = {}
    for r in rows:
        k = r[4].split("_", 4)[-1]
        kinds[k] = kinds.get(k, 0) + 1
    print(f"已解析 {len(rows)} 台客户端 -> {out}"
          + (f" / 明细 {a.detail}" if a.detail else ""))
    print(f"系统编码={system or '(缺)'}  所属系统={system_desc or '(缺)'}")
    print("类型后缀分组：" + ", ".join(f"{k} x{n}" for k, n in kinds.items()))
    if not a.template or not a.old_client:
        print("提醒：模板策略名 / 旧客户端名未填，生成命令前必须用 --template/--old-client 补齐",
              file=sys.stderr)


if __name__ == "__main__":
    main()
