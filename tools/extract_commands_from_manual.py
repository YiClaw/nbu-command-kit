#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""从官方《NetBackup 命令参考指南》的抽取结果，重建命令库的语法/选项/示例字段。

前置：先用 PDF 阅读工具把手册转成 Markdown（需保留 `<!-- Page N -->` 页标记）。
本脚本按「大纲 / 选项 / 示例」三段抽取，页码取自手册目录。

只做有据可查的抽取：大纲 → syntax，选项说明 → options，官方 EXAMPLES → example。
抽不到就留空并计入报告，不做任何推测补写。

用法：
  python3 tools/extract_commands_from_manual.py \
      --md /tmp/manual/commands.md --data data/commands.json \
      --out /tmp/candidates.json [--apply]
"""
import argparse
import json
import re
from pathlib import Path

SUBS = ['大纲', '描述', '选项', '示例', '说明', '返回值', '文件', '另请参见', '过程']
HEAD_RE = re.compile(r'^# ([A-Za-z][A-Za-z0-9_.\-]*)\s*$\n\n\1\s*[–-]\s*(.+)$', re.M)
PAGE_RE = re.compile(r'<!--\s*Page (\d+)\s*-->')
TOC_RE = re.compile(r'(?<![\w.\-])([A-Za-z][A-Za-z0-9_.\-]*)\s*\.{3,}\s*(\d+)')


def parse_sections(raw):
    """命令节 = `# 命令名` + 空行 + `命令名 – 描述`，只取第一次出现。"""
    marks = list(HEAD_RE.finditer(raw))
    out = {}
    for i, m in enumerate(marks):
        name = m.group(1)
        if name in out:
            continue
        end = marks[i + 1].start() if i + 1 < len(marks) else len(raw)
        out[name] = {'title': m.group(2).strip(), 'body': raw[m.end():end]}
    return out


def parse_toc(raw):
    """手册目录：命令名 → 印刷页码（只取第一次出现）。"""
    toc = {}
    for name, page in TOC_RE.findall(raw):
        toc.setdefault(name, int(page))
    return toc


def clean(s):
    s = re.sub(r'<!--.*?-->', ' ', s)
    s = re.sub(r'NetBackup 命令\s*\d+(\s+[A-Za-z][\w.\-]*)?', ' ', s)
    s = s.replace('\\_', '_').replace('\\*', '*').replace('\\', '')
    s = re.sub(r'\s+', ' ', s)
    return s.strip(' ,;；')


def split_sub(body):
    """按子标题切分正文，返回 {子标题: 文本}。"""
    pat = re.compile(r'^#{1,2}\s*(%s)\s*$' % '|'.join(SUBS), re.M)
    marks = list(pat.finditer(body))
    out = {}
    for i, m in enumerate(marks):
        end = marks[i + 1].start() if i + 1 < len(marks) else len(body)
        out[m.group(1)] = out.get(m.group(1), '') + body[m.end():end]
    return out


def forms_from_synopsis(sec, name):
    """「大纲」→ 各命令形态列表。做三类清洗，不改写语句本身。"""
    t = clean(sec)
    # 1) 平台标签（For UNIX / For Windows / UNIX only）只删标签词，不截断
    t = re.sub(r'\b(?:On|For)\s+(?:UNIX|Windows|Linux)(?:\s+and\s+Linux)?\s*(?:systems?)?\b\s*[:：]?', ' ', t)
    t = re.sub(r'\b(?:UNIX|Linux|Windows)\s*(?:and\s+Linux\s*)?(?:only|systems?)\s*[:：]', ' ', t)
    t = re.sub(r'在\s*(?:UNIX|Linux|Windows)\s*系统上', ' ', t)
    # 2) 末尾的命令路径说明不是语法的一部分，截断
    t = re.split(r'directory path (?:to|for) this command|install_path\\?NetBackup|'
                 r'The directory path', t)[0]
    t = re.sub(r'[,\s]+(?:the|The|on|On|for|For|此|在)\s*$', '', t)
    # 3) 抽取常把「命令名+第一个位置参数」粘连（bppolicynewpolicy_name），补空格
    t = re.sub(r'(?<![\w\-])%s(?=[A-Za-z0-9_])' % re.escape(name), name + ' ', t)
    t = t.strip(' ,;')
    if not t:
        return []
    idx = [m.start() for m in re.finditer(r'(?<![\w./\-])%s(?=\s|\[|$)' % re.escape(name), t)]
    out = []
    for i, p in enumerate(idx):
        end = idx[i + 1] if i + 1 < len(idx) else len(t)
        f = t[p:end].strip(' ,;')
        if f and f not in out:
            out.append(f)
    return out


def option_items(sec, name):
    """「选项」→ [(选项 与参数, 原文第一句说明)]，不概括、不补写。"""
    items, cur = [], None
    for ln in sec.splitlines():
        t = ln.strip()
        if not t:
            continue
        if re.match(r'^-{1,2}[A-Za-z][A-Za-z0-9_\-]*(\s|$)', t):
            cur = [t]
            items.append(cur)
        elif cur is not None:
            cur.append(t)
    out = []
    for blk in items:
        text = clean(' '.join(blk))
        m = re.match(r'^(-{1,2}[A-Za-z][A-Za-z0-9_\-]*)\s*(.*)$', text)
        if not m:
            continue
        opt, rest = m.group(1), m.group(2)
        body = opt.lstrip('-').lower()
        # 「-命令名」这类粘连伪选项来自示例标题，不是选项
        if body == name.lower() or (len(body) > 5 and name.lower().startswith(body)):
            continue
        cjk = re.search(r'[\u4e00-\u9fff]', rest)
        if not cjk:
            out.append((opt, ''))
            continue
        arg = rest[:cjk.start()].strip(' ,')
        meaning = re.split(r'[。；]', rest[cjk.start():])[0].strip()
        if len(meaning) > 44:
            meaning = meaning[:44] + '…'
        out.append((f'{opt} {arg}'.strip(), meaning))
    seen, res = set(), []
    for label, meaning in out:
        if label not in seen:
            seen.add(label)
            res.append((label, meaning))
    return res


def options_text(items, limit=6):
    if not items:
        return ''
    parts = [f'{lab} {mean}'.strip() for lab, mean in items[:limit]]
    txt = '；'.join(parts)
    if len(items) > limit:
        txt += f'；…（余 {len(items) - limit} 项见原文）'
    return txt


def examples_of(sec, name):
    """「示例」→ 真正的命令行。只收以命令名开头、且带选项或赋值的行。"""
    ex = []
    for line in sec.splitlines():
        if not line.startswith('#'):
            continue
        for part in re.split(r'\s+#\s+', line[1:].strip()):
            part = clean(part)
            if not part or part.split()[0].split('/')[-1] != name or part == name:
                continue
            if not (re.search(r'\s-[A-Za-z]', part) or '=' in part):
                continue
            ex.append(part)
    seen, out = set(), []
    for e in ex:
        if e not in seen:
            seen.add(e)
            out.append(e)
    return out


def pick_examples(exs, budget=2, limit=200):
    """优先取完整命令行，不把命令从中间截断。"""
    out = [e for e in exs if len(e) <= limit][:budget]
    if out:
        return out
    return [exs[0][:limit].rstrip() + '…'] if exs else []


def build_candidates(raw, cmds):
    sections = parse_sections(raw)
    toc = parse_toc(raw)
    cand, report = {}, []
    for c in cmds:
        name = c['name']
        if name not in sections:
            report.append((name, 'NO_SECTION'))
            continue
        subs = split_sub(sections[name]['body'])
        forms = forms_from_synopsis(subs.get('大纲', ''), name)
        if not forms:
            report.append((name, 'NO_SYNOPSIS'))
            continue
        opts = option_items(subs.get('选项', ''), name)
        exs = examples_of(subs.get('示例', ''), name)
        syn = ' ｜ '.join(forms[:3])
        if len(syn) > 600:
            syn = syn[:600].rstrip() + '…'
        cand[name] = {
            'syntax': syn,
            'forms': len(forms),
            'options': options_text(opts),
            'option_tokens': ' '.join(lab.split()[0] for lab, _ in opts),
            'example': '；'.join(pick_examples(exs)),
            'source_page': f'P.{toc.get(name, "?")}',
            'title': sections[name]['title'],
        }
        report.append((name, 'OK'))
    return cand, report


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--md', required=True, help='手册抽取出的 Markdown 路径')
    ap.add_argument('--data', required=True, help='commands.json 路径')
    ap.add_argument('--out', default='/tmp/nbu_candidates.json', help='候选结果输出路径')
    ap.add_argument('--apply', action='store_true', help='直接把候选写回 commands.json')
    args = ap.parse_args()

    md = Path(args.md)
    data = Path(args.data)
    raw = md.read_text(encoding='utf-8')
    cmds = json.loads(data.read_text(encoding='utf-8'))
    cand, report = build_candidates(raw, cmds)

    ok = sum(1 for _, s in report if s == 'OK')
    no_sec = [n for n, s in report if s == 'NO_SECTION']
    no_syn = [n for n, s in report if s == 'NO_SYNOPSIS']
    with_ex = sum(1 for v in cand.values() if v['example'])
    with_opt = sum(1 for v in cand.values() if v['options'])

    Path(args.out).write_text(json.dumps(cand, ensure_ascii=False, indent=1), encoding='utf-8')
    print(f'抽取成功 {ok}/{len(cmds)}｜手册无此命令 {len(no_sec)}｜有节无大纲 {len(no_syn)}')
    if no_sec:
        print('  手册无节：' + ' '.join(no_sec))
    if no_syn:
        print('  无大纲：  ' + ' '.join(no_syn))
    print(f'  含选项说明 {with_opt} 条，含官方示例 {with_ex} 条')
    print(f'  候选已写入 {args.out}')

    if args.apply:
        for c in cmds:
            v = cand.get(c['name'])
            if not v:
                c['source_kind'] = 'unverified'
                continue
            c.update(syntax=v['syntax'], options=v['options'], example=v['example'],
                     source_page=v['source_page'], source_kind='manual',
                     option_tokens=v['option_tokens'], forms=v['forms'])
        data.write_text(json.dumps(cmds, ensure_ascii=False, indent=1), encoding='utf-8')
        print(f'  已写回 {data}（建议先备份）')


if __name__ == '__main__':
    main()
