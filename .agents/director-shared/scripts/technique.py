"""按目的、术语或别名检索。正文直接来自技法页，不缓存剧本和使用记录。"""
import argparse
from functools import lru_cache
from pathlib import Path
import re
import sys

BASE = Path(__file__).resolve().parents[1]/'references'


def catalog():
    for index in sorted((BASE/'索引').glob('*.md')):
        for line in index.read_text(encoding='utf8').splitlines():
            # 现场反查表横跨多个页面。只有目录列表逐条声明技法名。
            if not line.startswith('- **'):
                continue
            match = re.search(r'\[([^\]]+)\]\(\.\./技法/([^/]+\.md)\)', line)
            if not match:
                continue
            group, filename = match.groups()
            names = line[match.end():].strip(' 。').split('、')
            for name in names:
                yield index.stem, group, filename, name, line[:match.start()]


@lru_cache(maxsize=None)
def blocks(filename):
    parts = re.split(r'^## (.+)$', (BASE/'技法'/filename).read_text(encoding='utf8'), flags=re.M)
    return dict(zip(parts[1::2], parts[2::2]))


def normalize(word):
    return re.sub(r'[\s_-]+', '', word.casefold())


def lookup(word):
    key = normalize(word)
    hits = []
    for field, group, filename, name, intent in catalog():
        body = blocks(filename).get(name, '').strip()
        if not body:
            sys.exit('索引与正文不一致 '+filename+' '+name)
        tags = re.search(r'^检索词　(.+)$', body, re.M)
        aliases = [normalize(tag) for tag in tags[1].split('、')] if tags else []
        options = [[normalize(name)], aliases, [normalize(field),normalize(group)],
                   [normalize(intent)], [normalize(body)]]
        scores = [(i if key in values and i < 2 else 2+i) for i,values in enumerate(options)
                  if key and any(key in v for v in values)]
        if scores:
            hits.append((min(scores),field,group,filename,name,body))
    return sorted(hits, key=lambda x:x[0])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('word', nargs='+', help='目的、领域或技法名，英文短语加引号')
    parser.add_argument('--read', action='store_true', help='按准确名称或唯一别名读取正文，可并列对照')
    parser.add_argument('--field', choices=sorted({row[0] for row in catalog()}),
                        help='限定检索专业，例如用 --field 表演 区分不同专业的试探')
    parser.add_argument('--limit', type=int, default=8, help='每个关键词最多返回几项，0 为不限')
    args = parser.parse_args()
    if args.limit < 0:
        parser.error('条数不能为负')
    seen = set()
    output = []
    for word in args.word:
        hits = [row for row in lookup(word) if not args.field or row[1] == args.field]
        if not hits:
            sys.exit('未命中 '+word+'，尝试短词或打开专业索引。')
        if args.read:
            matches = [row for row in hits if row[0] in (0,1)]
            if matches and matches[0][0] == 0:
                matches = matches[:1]
            if len(matches) != 1:
                candidates = matches or hits[:6]
                sys.exit('请指定技法名 '+word+'，候选 '+'、'.join(row[4] for row in candidates))
            hits = matches
        elif args.limit and len(hits)>args.limit:
            output.append(f'{word} 命中 {len(hits)} 项，显示前 {args.limit} 项。用 --limit 0 展开。')
            hits = hits[:args.limit]
        for _,field,group,filename,name,body in hits:
            if name in seen:
                continue
            seen.add(name)
            if args.read:
                output.append(f'{field} / 技法/{filename} / {name}\n{body}\n')
            else:
                lead = re.sub(r'^检索词　.+\n+', '', body).split('。')[0][:40]
                output.append(f'{field} / {group} / {name}　{lead}')
    print('\n'.join(output))


if __name__ == '__main__':
    main()
