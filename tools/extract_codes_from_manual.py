#!/usr/bin/env python3
"""从官方《NetBackup 状态码参考指南》抽取结果，重建状态码库字段。

前置：先用 PDF 阅读工具把手册转成 Markdown（保留 `<!-- Page N -->` 页标记），
本脚本据此按「消息 / 说明 / 建议操作」三段抽取，页脚页码用于核对印刷页码。

只做有据可查的抽取：消息→title、说明→meaning/causes、建议操作→steps、页码→source_page。
抽不到就留空并计入报告，不做任何推测补写。

清洗项（逐条可复核）：
  1. 去掉 `<!-- Page N -->` 页标记与 `<!-- Image omitted -->`，按位置换算印刷页码；
  2. 去掉页脚 `<章节名> <页码> <章节名>`（常粘连在正文行末）与跨页处残留的孤立页码；
  3. 去掉页眉残留（页首单独成行的章节名）；
  4. 章节首页的引言（「本章节包括下列主题」「这些状态码既会由…发出」）不计入上一条；
  5. 去掉被误提为标题的正文行（如 `### 操作将失败。`）的 `#` 前缀；
  6. 去掉超链接样板句「单击此处查看 Veritas 技术支持网站…」；
  7. 还原 Markdown 转义（`\\_` → `_`，`\\\\` → `\\`）；
  8. 中文硬换行合并：断点任一侧是中文则不补空格，两侧都是西文才补一个空格；
  9. 合并被两端对齐排版撑开的中文行内空格（`反 映出来` → `反映出来`）。

用法：
  python3 tools/extract_codes_from_manual.py --md manual.md --out /tmp/codes_candidates.json
"""
import argparse
import json
import re
from pathlib import Path

# 章节名：长名在前，避免「NetBackup 状态码」抢先匹配「NetBackup KMS 状态码」
CHAPTERS = [
    ('NetBackup 警报通知状态码', 'alert'),
    ('NetBackup KMS 状态码', 'kms'),
    ('NetBackup 状态码', 'netbackup'),
    ('介质管理器状态码', 'media'),
    ('设备配置状态码', 'devcfg'),
    ('设备管理状态码', 'devmgmt'),
    ('机械手错误状态码', 'robot_err'),
    ('机械手状态码', 'robot'),
    ('安全服务状态码', 'security'),
]
CH_NAME = dict(CHAPTERS)
CH_ALT = '|'.join(re.escape(n) for n, _ in CHAPTERS)
ENTRY_RE = re.compile(r'^#{0,6}\s*(?P<ch>%s)\s*[:：]?\s*(?P<num>\d+)\s*$' % CH_ALT)
BARE_CH_RE = re.compile(r'^#{0,6}\s*(?P<ch>%s)\s*$' % CH_ALT)
HEADING_RE = re.compile(r'^#{1,6}\s*')
PAGE_RE = re.compile(r'^<!--\s*Page\s+(\d+)\s*-->$')
FOOTER_TAIL_RE = re.compile(r'\s*(?:%s)\s*\d{1,5}\s*(?:(?:%s)\s*)?$' % (CH_ALT, CH_ALT))
FOOTER_HEAD_RE = re.compile(r'^\s*(?:%s)\s*\d{1,5}\s*(?:(?:%s)\s*)?' % (CH_ALT, CH_ALT))
BOILERPLATE = '单击此处查看 Veritas 技术支持网站中有关此状态码的技术说明和其他信息。'
FIELD_RE = re.compile(r'(消息|说明|建议操作)\s*[:：]')
CJK = r'\u3000-\u303f\u4e00-\u9fff\uff00-\uffef'
CJK_ONE = r'[\u3000-\u303f\u4e00-\u9fff\uff00-\uffef]'


MD_ESCAPE_RE = re.compile(r'\\([\\`*_{}\[\]()#+\-.!])')


def unescape(t):
    """还原 Markdown 转义；Windows 路径里的单个反斜杠后面不跟这些符号，不受影响。"""
    return MD_ESCAPE_RE.sub(r'\1', t)


def tidy(t):
    """合并两端对齐撑开的行内空格，不改动西文之间的空格。"""
    t = re.sub(r'(?<=%s)[ \t]+(?=%s)' % (CJK_ONE, CJK_ONE), '', t)
    t = re.sub(r'\s+([，。；：、）】》”])', r'\1', t)
    t = re.sub(r'([（【《“])\s+', r'\1', t)
    return t.strip()


def smart_join(left, right):
    if not left:
        return right
    if not right:
        return left
    a, b = left[-1], right[0]
    if re.match(CJK_ONE, a) or re.match(CJK_ONE, b):
        return left + right
    if a == ' ' or b == ' ':
        return left + right
    return left + ' ' + right


def parse(md_text):
    lines = md_text.splitlines()
    page = 1
    entries = []
    seen_chapter = set()      # 已出现过条目的章节
    cur = None
    block = []
    at_page_top = False
    skipping_intro = False    # 章节首页引言区

    def close_block():
        nonlocal block
        if cur is not None and block:
            cur['blocks'].append(block)
        block = []

    for line in lines:
        s = line.strip()
        m = PAGE_RE.match(s)
        if m:
            page = int(m.group(1))
            at_page_top = True
            continue
        if not s:
            close_block()
            continue
        m = ENTRY_RE.match(s)
        if m:
            close_block()
            ch = CH_NAME[m.group('ch')]
            cur = {'ch': ch, 'ch_name': m.group('ch'), 'num': int(m.group('num')),
                   'page': page, 'blocks': [], 'raw': []}
            entries.append(cur)
            seen_chapter.add(ch)
            skipping_intro = False
            at_page_top = False
            continue
        # 章节名单独成行：章节首页 → 跳过引言；章内页眉 → 直接丢弃该行
        mb = BARE_CH_RE.match(s)
        if mb:
            ch = CH_NAME[mb.group('ch')]
            close_block()
            if ch not in seen_chapter:
                cur = None
                skipping_intro = True
            at_page_top = False
            continue
        if skipping_intro:
            continue
        if cur is None:
            at_page_top = False
            continue
        text = unescape(HEADING_RE.sub('', s))
        if text.startswith('<!--'):
            continue
        cur['raw'].append(text)
        if at_page_top:
            text = FOOTER_HEAD_RE.sub('', text).strip()
            at_page_top = False
            if not text:
                continue
        block.append(text)

    close_block()
    return entries, page


def clean_block(raw):
    """块内合并成一个字符串，顺手清掉块尾的页脚与孤立页码。"""
    lines = list(raw)
    lines[-1] = FOOTER_TAIL_RE.sub('', lines[-1])
    if not lines[-1].strip() and len(lines) > 1:
        lines.pop()
    joined = ''
    for ln in lines:
        joined = smart_join(joined, ln)
    joined = joined.replace(BOILERPLATE, ' ')
    joined = re.sub(r'(?<=[。！？；：])[ ]\d{1,4}$', '', joined)
    return tidy(joined)


TERMINAL = set('。！？；：.!?;:）】》”"')
LOG_LINE_RE = re.compile(r'^\s*\[?\d{1,2}:\d{2}:\d{2}|^\s*\d{1,2}/\d{1,2}/\d{2,4}\b|^\s*<\d+>')


def merge_segments(segs):
    """跨页断句还原：上一段没有句末标点就与下一段接起来。

    典型场景：`（在Windows` + 页脚 + 换页 + `上，这些后台驻留程序是…）`，
    以及被误提为标题的 `### 操作将失败。` 接在「则还原」之后。
    下一段以项目符号开头时一律不接，避免把两条并列项粘连。
    """
    out = []
    for seg in segs:
        seg = seg.strip()
        if not seg:
            continue
        mergeable = (
            out
            and out[-1][-1] not in TERMINAL
            and not seg.startswith('■')
            and not LOG_LINE_RE.match(seg)
            and not LOG_LINE_RE.match(out[-1])
        )
        if mergeable:
            out[-1] = smart_join(out[-1], seg)
        else:
            out.append(seg)
    return out


FIELD_ORDER = {'消息': 0, '说明': 1, '建议操作': 2}
FIELD_LEAD = set('。；：！？)）】 ')


def split_fields(blocks):
    """按「消息→说明→建议操作」切字段。

    两个约束：字段只能按上述顺序出现一次以上（不进不退），且标记必须在
    块首或紧跟句末标点——否则「…类似下面的消息：」这种正文里的「消息：」
    会被误判成字段标记，把后面整段正文吞进标题（code 11 踩过）。
    """
    fields = {'消息': [], '说明': [], '建议操作': []}
    cur = None
    cur_idx = -1
    for raw in blocks:
        text = clean_block(raw)
        if not text:
            continue
        pos = 0
        while True:
            m = None
            for mm in FIELD_RE.finditer(text, pos):
                if FIELD_ORDER[mm.group(1)] <= cur_idx:
                    continue
                # 「建议操作」四字几乎不会出现在正文中（PDF 常把它与上句粘连成
                # 「…数目建议操作:」），只要顺序合法就认；两字标记仍要求句首/句末。
                if (mm.group(1) != '建议操作' and mm.start() > 0
                        and text[mm.start() - 1] not in FIELD_LEAD):
                    continue
                m = mm
                break
            if not m:
                if cur and text[pos:].strip():
                    fields[cur].append(text[pos:].strip())
                break
            if cur and text[pos:m.start()].strip():
                fields[cur].append(text[pos:m.start()].strip())
            cur = m.group(1)
            cur_idx = FIELD_ORDER[cur]
            pos = m.end()
    return {k: merge_segments(v) for k, v in fields.items()}


def norm_item(t):
    """条目文本归一：去掉分隔用的句号/分号/冒号，保留原文用词。"""
    t = t.strip().strip('；;，, ').strip()
    return t.rstrip('。：:；;，,、 ').strip()


def into_parts(segments):
    """把片段拆成 (叙述段落, 项目符号条目)。"""
    paras, bullets = [], []
    for seg in segments:
        seg = seg.strip()
        if not seg:
            continue
        if seg.startswith('■'):
            for item in seg.split('■'):
                it = norm_item(tidy(item))
                if it:
                    bullets.append(it)
        elif '■' in seg:
            head, _, rest = seg.partition('■')
            if head.strip():
                paras.append(tidy(head.strip()))
            for item in rest.split('■'):
                it = norm_item(tidy(item))
                if it:
                    bullets.append(it)
        else:
            paras.append(seg)
    return paras, bullets


def build_entry(e):
    fields = split_fields(e['blocks'])
    title_paras, title_bullets = into_parts(fields['消息'])
    first = (title_paras + title_bullets)[:1]
    title = (first[0] if first else '').strip()

    mean_paras, causes = into_parts(fields['说明'])
    meaning = '\n'.join(p for p in mean_paras if p)

    act_paras, steps = into_parts(fields['建议操作'])
    # 按原文顺序保留，不丢内容；若首条是「以冒号收尾」的引导句，单列为 intro
    steps = act_paras + steps
    steps_intro = ''
    if steps and steps[0].endswith(('：', ':')):
        steps_intro = steps.pop(0)
    return {
        'chapter': e['ch'],
        'chapter_name': e['ch_name'],
        'title': title,
        'meaning': meaning,
        'causes': '；'.join(causes),
        'steps': steps,
        'steps_intro': steps_intro,
        'source_page': f'P.{e["page"]}',
        '_meta': {'causes_items': len(causes)},
    }


def _nospace(t):
    return re.sub(r'[\s\\]', '', t)


def verify(out, entries):
    """逐字校验：标题与每个步骤的首段必须能在该条原文中找到。"""
    bad_title, bad_steps, total_steps, hit_steps = [], [], 0, 0
    for e in entries:
        key = f'{e["ch"]}:{e["num"]}'
        v = out.get(key)
        if not v:
            continue
        raw = _nospace('\n'.join(e['raw']))
        if v['title'] and _nospace(v['title'])[:12] not in raw:
            bad_title.append((key, v['title'][:40]))
        for st in v['steps']:
            probe = _nospace(st)[:16]
            total_steps += 1
            if probe and probe in raw:
                hit_steps += 1
            else:
                bad_steps.append((key, st[:50]))
    print(f'\n逐字校验：标题命中 {len(out) - len(bad_title)}/{len(out)}；'
          f'步骤首段命中 {hit_steps}/{total_steps}')
    if bad_title:
        print('  标题未命中:', bad_title[:6])
    if bad_steps:
        print('  步骤未命中样例:', bad_steps[:5])


def expand_codes(code):
    """把「27 / 63」「73–77」这类合并码展开成单码列表。"""
    nums = []
    for part in re.split(r'\s*/\s*', str(code)):
        m = re.match(r'^(\d+)\s*[–\-]\s*(\d+)$', part)
        if m:
            nums.extend(range(int(m.group(1)), int(m.group(2)) + 1))
        elif part.strip().isdigit():
            nums.append(int(part))
    return nums


def merge_into_data(cand, data_path):
    """官方原文替换内容字段；分组/风险等级是我们的人工分类，按单码继承保留。"""
    path = Path(data_path)
    old = json.loads(path.read_text(encoding='utf-8'))
    meta = {}
    for e in old:
        for n in expand_codes(e['code']):
            meta[n] = {k: e.get(k, '') for k in ('group', 'risk', 'risk_note')}
    order = []
    for e in old:
        for n in expand_codes(e['code']):
            if n not in order:
                order.append(n)

    new, miss = [], []
    for n in order:
        v = cand.get(f'netbackup:{n}')
        if not v:
            hits = [c for k, c in cand.items() if k.endswith(f':{n}')]
            v = hits[0] if hits else None
        if not v:
            miss.append(n)
            continue
        m = meta.get(n, {})
        new.append({
            'code': str(n),
            'codes': [str(n)],
            'title': v['title'],
            'group': m.get('group', ''),
            'risk': m.get('risk', 'normal'),
            'meaning': v['meaning'],
            'causes': v['causes'],
            'steps': v['steps'],
            'steps_intro': v.get('steps_intro', ''),
            'source_page': v['source_page'],
            'source_kind': 'manual',
            'chapter': v['chapter'],
            'chapter_name': v['chapter_name'],
            'risk_note': m.get('risk_note', ''),
        })
    print(f'写回状态码: {len(new)} 条（原 {len(old)} 条展开后 {len(order)} 个单码）'
          f'；官方手册未收录: {len(miss)} {miss[:6]}')
    path.write_text(json.dumps(new, ensure_ascii=False, indent=1), encoding='utf-8')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--md', required=True, help='手册 Markdown 路径')
    ap.add_argument('--out', default='/tmp/codes_candidates.json', help='候选输出路径')
    ap.add_argument('--data', help='status-codes.json 路径（配合 --apply 使用）')
    ap.add_argument('--apply', action='store_true',
                    help='把抽取结果写回 --data（保留人工分组与风险等级）')
    args = ap.parse_args()

    raw = Path(args.md).read_text(encoding='utf-8')
    entries, total_pages = parse(raw)
    from collections import Counter
    print(f'章节条目总数: {len(entries)}   手册共 {total_pages} 页')
    print('按章节:', dict(Counter(e['ch'] for e in entries)))

    out = {}
    dup = []
    for e in entries:
        key = f'{e["ch"]}:{e["num"]}'
        if key in out:
            dup.append(key)
        out[key] = build_entry(e)
    print(f'抽出条目: {len(out)}   重复编号: {len(dup)} {dup[:5]}')

    # 分字段质检
    miss_title = [k for k, v in out.items() if not v['title']]
    miss_mean = [k for k, v in out.items() if not v['meaning']]
    miss_steps = [k for k, v in out.items() if not v['steps']]
    with_causes = sum(1 for v in out.values() if v['causes'])
    print(f'缺消息: {len(miss_title)}   缺说明: {len(miss_mean)}   缺建议操作: {len(miss_steps)}')
    print(f'说明含项目符号（转 causes）: {with_causes} 条')
    if miss_title[:5]:
        print('  缺消息样例:', miss_title[:5])
    if miss_mean[:8]:
        print('  缺说明样例:', [(k, out[k]['title'][:20]) for k in miss_mean[:8]])

    # 页脚页码 − PDF 页序，用于确认印刷页与实际页一致
    offs = Counter()
    for e in entries:
        for blk in e['blocks']:
            for ln in blk:
                m = re.search(r'(?:%s)\s*(\d{1,5})\s*(?:%s)?\s*$' % (CH_ALT, CH_ALT), ln)
                if m:
                    offs[int(m.group(1)) - e['page']] += 1
    print('页脚页码 − PDF 页序:', dict(offs.most_common(4)))

    verify(out, entries)

    if args.apply:
        merge_into_data(out, args.data)

    Path(args.out).write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding='utf-8')
    print('写入', args.out)


if __name__ == '__main__':
    main()
