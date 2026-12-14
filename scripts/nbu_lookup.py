#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""NetBackup 命令台离线检索工具。不联网、不连 NBU、只读本地 data/*.json。

用法：
  python3 scripts/nbu_lookup.py cmd bpbackup         # 查指定命令（含别名模糊）
  python3 scripts/nbu_lookup.py code 58              # 查指定状态码
  python3 scripts/nbu_lookup.py scene 重删           # 按关键词搜场景
  python3 scripts/nbu_lookup.py search 磁带           # 全库搜索（命令+场景+状态码）
  python3 scripts/nbu_lookup.py risk                 # 列出全部高危命令
  python3 scripts/nbu_lookup.py risk --medium        # 含中危
  python3 scripts/nbu_lookup.py group                # 列出命令分组与数量
  python3 scripts/nbu_lookup.py group 存储            # 查某分组下的命令
  python3 scripts/nbu_lookup.py stats                # 数据收录完整度统计

退出码：0 有结果；1 无结果；2 用法错误。
"""
import json
import re
import sys
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / 'data'
RISK_LABEL = {'high': '【高】', 'medium': '【中】', 'low': '', 'normal': ''}
# 视为「未收录」的占位值：官方未给示例时数据里就是这些，不能当内容展示
PLACEHOLDER = {'', '。', '无', '-', '【待确认】', '【待确认】。'}
GENERIC_SYNTAX = re.compile(r'^\S+ \[options\]\.?$')


def load(name):
    p = DATA / f'{name}.json'
    if not p.exists():
        sys.exit(f'数据文件缺失: {p}\n请确认 data/ 与 scripts/ 同在技能目录内。')
    return json.loads(p.read_text(encoding='utf-8'))


def _semantic(c):
    """把一条命令拆成可信字段：返回 (真实语法, 生效选项, 生效示例, 完整度等级)。

    空串与「【待确认】」占位、以及 `cmd [options]` 这类泛化语法一律视为未收录——
    宁可少展示，也不能把占位符当成官方语法给用户看。
    """
    syn = (c.get('syntax') or '').strip()
    real_syn = bool(syn) and syn not in PLACEHOLDER and not GENERIC_SYNTAX.match(syn)
    opt = '' if (c.get('options') or '').strip() in PLACEHOLDER else c['options'].strip()
    ex = '' if (c.get('example') or '').strip() in PLACEHOLDER else c['example'].strip()
    if real_syn and (opt or ex):
        level = 'full'
    elif real_syn or opt or ex:
        level = 'partial'
    else:
        level = 'index'
    return (syn if real_syn else ''), opt, ex, level


def fmt_cmd(c, verbose=True):
    risk = RISK_LABEL.get(c['risk'], '')
    lines = [f"{risk}{c['name']} — {c['purpose']}  [{c['group']}]"]
    if not verbose:
        return lines[0]
    syn, opt, ex, level = _semantic(c)
    if c['aliases']:
        lines.append(f"  别名: {', '.join(c['aliases'])}")
    if level == 'index':
        lines.append('  收录程度: 索引条目 —— 仅名称/分组/风险/页码，语法与示例未收录')
    else:
        if syn:
            lines.append(f"  语法: {syn}")
        if opt:
            lines.append(f"  常用选项: {opt}")
        if ex:
            lines.append(f"  示例: {ex}")
        if level == 'partial':
            lines.append('  收录程度: 部分 —— 上述之外的其他选项/示例未收录')
    if c['source_page']:
        lines.append(f"  来源: {c['source_page']}")
    return '\n'.join(lines)


def fmt_code(c):
    risk = RISK_LABEL.get(c['risk'], '')
    group = c.get('group') or c.get('chapter_name') or ''
    head = f"{risk}状态码 {c['code']} — {c['title']}"
    if group:
        head += f"  [{group}]"
    lines = [head]
    if c['meaning']:
        for i, para in enumerate(c['meaning'].split('\n')):
            lines.append(('  含义: ' if i == 0 else '        ') + para)
    if c.get('causes'):
        lines.append(f"  常见原因: {c['causes']}")
    if c.get('steps_intro') or c['steps']:
        intro = c.get('steps_intro') or ''
        lines.append('  建议操作:' + (f' {intro}' if intro else ''))
        for i, st in enumerate(c['steps'], 1):
            lines.append(f"    {i}. {st}")
    if c.get('risk_note'):
        lines.append(f"  风险: {c['risk_note']}")
    if c.get('source_page'):
        src = c['source_page']
        if c.get('source_kind') == 'manual':
            src += '（官方《状态码参考指南》'
            if c.get('chapter_name'):
                src += f"·{c['chapter_name']}"
            src += '）'
        lines.append(f"  来源: {src}")
    return '\n'.join(lines)


def fmt_scene(s):
    risk = '【高风险】' if s['risk'] == 'high' else ''
    lines = [f"{risk}{s['id']}｜{s['title']}  [{s['group']}]"]
    if s['scene']:
        lines.append(f"  场景: {s['scene']}")
    if s['components']:
        lines.append(f"  组件: {s['components']}")
    if s['commands']:
        lines.append(f"  命令/路径: {s['commands']}")
    if s['source']:
        lines.append(f"  来源: {s['source']}")
    return '\n'.join(lines)


def cmd_by_name(key):
    cmds = load('commands')
    k = key.lower().lstrip('`')
    exact = [c for c in cmds if c['name'].lower() == k or k in [a.lower() for a in c['aliases']]]
    if exact:
        return exact
    # 模糊：包含关系
    return [c for c in cmds if k in c['name'].lower() or any(k in a.lower() for a in c['aliases'])]


def expand_key(key):
    """把 `73-77`、`73–77`、`25,63`、`25/63` 展开成单码列表。"""
    out = []
    for part in re.split(r'[,，/\s]+', key.replace('–', '-').replace('—', '-')):
        part = part.strip()
        if not part:
            continue
        m = re.match(r'^(\d+)\s*-\s*(\d+)$', part)
        if m:
            a, b = int(m.group(1)), int(m.group(2))
            out.extend(str(x) for x in range(min(a, b), max(a, b) + 1))
        else:
            out.append(part)
    return out


def codes_by_key(key):
    codes = load('status-codes')
    key = key.replace('–', '-')
    # 1) 精确匹配优先：58 不应命中 158
    exact = [c for c in codes if key == c['code'] or key in c['codes']]
    if exact:
        return exact
    # 2) 区间/列表形式（如 64-68、25/63），逐个成员匹配
    parts = expand_key(key)
    hits = []
    for c in codes:
        if c['code'] in parts or any(p in c['codes'] for p in parts):
            hits.append(c)
    if hits:
        return hits
    # 3) 兜底：子串匹配（用户可能只记得部分）
    return [c for c in codes if key in c['code']]


def search_all(kw):
    kw_l = kw.lower()
    cmds = load('commands')
    codes = load('status-codes')
    scenes = load('scenarios')
    out = []

    hit_c = [c for c in cmds if kw_l in json.dumps(c, ensure_ascii=False).lower()]
    hit_s = [s for s in codes if kw_l in json.dumps(s, ensure_ascii=False).lower()]
    hit_sc = [s for s in scenes if kw_l in json.dumps(s, ensure_ascii=False).lower()]

    if hit_c:
        out.append(f'== 命令 {len(hit_c)} 条 ==')
        out.extend('  ' + fmt_cmd(c, verbose=False) for c in hit_c)
    if hit_s:
        out.append(f'== 状态码 {len(hit_s)} 条 ==')
        out.extend(f"  {RISK_LABEL.get(s['risk'],'')}状态码 {s['code']} — {s['title']}" for s in hit_s)
    if hit_sc:
        out.append(f'== 场景 {len(hit_sc)} 条 ==')
        out.extend(f"  {s['id']}｜{s['title']}  [{s['group']}]" for s in hit_sc)
    if not out:
        out.append(f'无匹配: {kw}')
    return '\n'.join(out), len(hit_c) + len(hit_s) + len(hit_sc)


def list_risk(include_medium=False):
    cmds = load('commands')
    codes = load('status-codes')
    tiers = ['high'] + (['medium'] if include_medium else [])
    lines = []
    for t in tiers:
        hs = [c for c in cmds if c['risk'] == t]
        if hs:
            lines.append(f'== 命令（{ "高" if t=="high" else "中" }危）{len(hs)} 条 ==')
            lines.extend('  ' + fmt_cmd(c, verbose=False) for c in hs)
    hc = [c for c in codes if c['risk'] == 'high']
    if hc:
        lines.append(f'== 高危状态码 {len(hc)} 条 ==')
        lines.extend(f"  状态码 {c['code']} — {c['title']}" for c in hc)
    return '\n'.join(lines)


def list_groups():
    cmds = load('commands')
    counts = {}
    for c in cmds:
        counts.setdefault(c['group'], []).append(c)
    lines = []
    for g, items in counts.items():
        h = sum(1 for x in items if x['risk'] == 'high')
        lines.append(f'{g}：{len(items)} 条' + (f'（高危 {h}）' if h else ''))
    return '\n'.join(lines)


def show_stats():
    """收录来源与完整度统计——让 README 里的数字可被一条命令自证。"""
    cmds = load('commands')
    codes = load('status-codes')
    scenes = load('scenarios')
    man = [c for c in cmds if c.get('source_kind') == 'manual']
    other = [c for c in cmds if c.get('source_kind') != 'manual']
    with_ex = [c for c in man if (c.get('example') or '').strip()]
    with_opt = [c for c in man if (c.get('options') or '').strip()]
    lines = [
        f'命令库收录情况（共 {len(cmds)} 条）',
        f'  官方手册抽取（《NetBackup 10.5 命令参考指南》）：{len(man)} 条',
        f'    含官方「大纲」语法：{len(man)} 条',
        f'    含官方选项说明：  {len(with_opt)} 条',
        f'    含官方示例：      {len(with_ex)} 条',
        f'  手册未收录（仅名称/分组/风险/页码）：{len(other)} 条',
    ]
    if other:
        lines.append('    ' + ' '.join(c['name'] for c in other))
    lines += [
        '',
        f'状态码库（共 {len(codes)} 条）',
        f"  官方手册抽取（《NetBackup 10.5 状态码参考指南》）：{sum(1 for c in codes if c.get('source_kind') == 'manual')} 条",
        f"  含官方「建议操作」步骤：{sum(1 for c in codes if c['steps'])} 条",
        f"  含官方「说明」项目符号原因：{sum(1 for c in codes if c.get('causes'))} 条",
        '',
        f'场景: {len(scenes)} 条',
        f"高危命令: {sum(1 for c in cmds if c['risk'] == 'high')} 条"
        f"    高危状态码: {sum(1 for c in codes if c['risk'] == 'high')} 条",
        '',
        '语法/选项/示例均取自官方手册，未改写；页码为原文印刷页，可按页回溯。',
    ]
    return '\n'.join(lines)


def usage():
    print(__doc__)
    return 2


def main(argv):
    if len(argv) < 2:
        return usage()
    action, args = argv[1], argv[2:]

    if action == 'cmd':
        if not args:
            return usage()
        hits = cmd_by_name(args[0])
        if not hits:
            print(f'未找到命令: {args[0]}')
            return 1
        print('\n\n'.join(fmt_cmd(c) for c in hits))
        return 0

    if action == 'code':
        if not args:
            return usage()
        hits = codes_by_key(args[0])
        if not hits:
            print(f'未找到状态码: {args[0]}')
            return 1
        print('\n\n'.join(fmt_code(c) for c in hits))
        return 0

    if action == 'scene':
        if not args:
            return usage()
        kw = args[0].lower()
        hits = [s for s in load('scenarios') if kw in json.dumps(s, ensure_ascii=False).lower()]
        if not hits:
            print(f'未找到场景: {args[0]}')
            return 1
        print('\n\n'.join(fmt_scene(s) for s in hits))
        return 0

    if action == 'search':
        if not args:
            return usage()
        text, n = search_all(args[0])
        print(text)
        return 0 if n else 1

    if action == 'risk':
        print(list_risk(include_medium='--medium' in args))
        return 0

    if action == 'group':
        if args:
            kw = args[0]
            hits = [c for c in load('commands') if kw in c['group']]
            if not hits:
                print(f'未找到分组: {kw}')
                return 1
            print('\n'.join('  ' + fmt_cmd(c, verbose=False) for c in hits))
            return 0
        print(list_groups())
        return 0

    if action == 'stats':
        print(show_stats())
        return 0

    return usage()


if __name__ == '__main__':
    sys.exit(main(sys.argv))
