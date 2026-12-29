"""导演项目检查、显式同步、单镜材料与分段初看。Python 3.9+，仅标准库。"""
import argparse
import difflib
import contextlib
import io
import re
import sys
import tempfile
import os
from decimal import Decimal
from pathlib import Path
from urllib.parse import unquote

SCENE = re.compile(r'^##[ \t　]+(场[^\s｜|]+)(.*)$', re.M)
ANCHOR = re.compile(r'<a\s+id="([^"]+)"></a>')
FIELD = re.compile(r'^\*\*(原戏|入镜|画面|声音|拍法|出镜|接续|剪辑|制作|初看)\*\*[ \t　]*', re.M)
TITLE = re.compile(r'###\s*镜\s*(\d+)\s*[｜|]\s*(\d+(?:\.\d+)?)\s*秒\s*')
LINK = re.compile(r'\[(.*?)\]\(([^)\n]+)\)')
# 仅提取明确的发声或文字候选，保留相同短句出现的次数和次序。
DISPLAY = re.compile(r'^\*\*([^*\n]+)\*\*\s*[“"](.*)[”"]\s*$')
SCREEN = re.compile(r'(?:屏幕(?:上)?(?:显示|显出|出现)|屏显|屏上(?:显示|显出|出现))(?:一行字)?[：:\s]*[“"]([^”"\n]+)[”"]')
DIALOG = re.compile(r'^\s*([^\s：:“"（(]{1,16})(?:[（(].*?[）)])?\s*[：:]\s*[“"](.*)[”"]\s*$')
SEP = '〔分段〕'


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def read(path):
    return path.read_text(encoding='utf-8-sig')


def chunks(text, pattern):
    hits = list(pattern.finditer(text))
    for i, match in enumerate(hits):
        yield match, text[match.end():hits[i + 1].start() if i + 1 < len(hits) else None].strip()


def sections(text):
    return [(m[1], ANCHOR.sub('', body).strip()) for m, body in chunks(text, SCENE)]


def section(text, name):
    matches = [v for m, v in chunks(text, re.compile(r'^##[ \t　]+(.+)$', re.M)) if m[1].strip() == name]
    require(len(matches) == 1 and matches[0], '章节缺失、为空或重复 '+name)
    return matches[0]


def inventory(text):
    rows = []
    for m in SCENE.finditer(text):
        estimate = re.search(r'约\s*(\d+(?:\.\d+)?)\s*秒', m[2])
        rows.append((m[1], Decimal(estimate[1]) if estimate else None))
    require(rows, '没有识别到二级场次标题，需要人工检查原文格式')
    print('、'.join(x for x, _ in rows))
    print(len(rows), '场。已标时长合计', sum(t or 0 for _, t in rows), '秒。未标', sum(t is None for _, t in rows), '场')
    require(len(set(x for x, _ in rows)) == len(rows), '原文有同号场次，先按段落消歧')


SCREEN_NAMES = {"屏显","海报","屏幕文字","招牌","字幕","画面文字"}
SCREEN_NOTE = re.compile(r'[（(][^）)]*屏显[^）)]*[）)]')
REPLAY_NOTE = re.compile(r'原声复用|复用.*?原声|剪接.*?原声|原声重放|重放原声')
CHANNEL = re.compile(r'画外|画内|旁白|内心独白|电话|语音消息|广播|免提|录音')
BARE = re.compile(r'([\w·]{1,16})(?:[（(][^）)]*[）)])*\s*[：:]\s*(\S.*)')
NON_SPEAKERS = {'时间','地点','场景','人物','动作','画面','声音','音效','环境音','音响',
                '演法提示','导演提示','导演意图','同步提示','备注','说明','时长','提示','现场','排演'}


def sound_cue(label):
    # 只读署名里的说明，避免将对白里提到的电话或原声误作声音指令。
    note = '，'.join(re.findall(r'[（(]([^）)]*)[）)]', label))
    channels = tuple(sorted(set(CHANNEL.findall(note))))
    if not REPLAY_NOTE.search(note):
        return '对白', channels, ()
    # 保留明确的来源和句序，兼容“剪接场一的两句原声”和“原声复用，场一/镜01/第2句”。
    refs = tuple(re.findall(r'场[一二三四五六七八九十百零〇两\d]+续*|第?[一二三四五六七八九十百零〇两\d]+场|/\d+/\d+|镜\d+|第?[一二三四五六七八九十百零〇两\d]+句', note))
    return '原声复用', channels, refs


def candidates(text, include_bare=False):
    """提取说者、原话、载体、发声方式和复用来源。无引号的行只用于原稿比对。"""
    for line in text.splitlines():
        display = DISPLAY.fullmatch(line.strip())
        clean = line.replace('**', '').strip()
        match = display or DIALOG.fullmatch(clean)
        if not match and include_bare:
            bare = BARE.fullmatch(clean)
            if bare and bare[1] not in NON_SPEAKERS and not bare[1].isdigit() and not SCREEN.search(line):
                match = bare
        if match:
            label = (line if display else clean)[:match.start(2)]
            if SCREEN.fullmatch(line.strip()):
                yield '屏显', match[2], '屏显', (), ()
                continue
            if display or match[1] in SCREEN_NAMES or SCREEN_NOTE.search(label):
                yield match[1], match[2], '屏显', (), ()
            else:
                yield match[1], match[2], *sound_cue(label)
        else:
            for value in SCREEN.findall(line):
                yield '屏显', value, '屏显', (), ()


def quoted_lines(text):
    """保留分镜检查器使用的三字段接口。"""
    for who, words, kind, _, _ in candidates(text):
        yield who, words, kind


def lines(text):
    return [(who,words) for who,words,_ in quoted_lines(text)]


def compare(source, script, target=None, *, script_only=False):
    original = sections(source)
    if target:
        original=[row for row in original if row[0]==target]
    require(original, '原文没有识别到场次，需人工核对')
    if [s for s, _ in original] != [s for s, _ in script]:
        print('待核 原稿与交付范围、场号或顺序不同')
        return True
    warnings = False
    count = 0
    for (key, before), (_, after) in zip(original, script):
        left, right = list(candidates(before, True)), list(candidates(after, True))
        # 明确的屏显可改用通用标签。相同人名和原话不能掩盖消息变对白或复听变重念。
        for i,((who,words,kind,voice,refs),(new_who,new_words,new_kind,new_voice,new_refs)) in enumerate(zip(left,right)):
            if words!=new_words:
                continue
            if kind==new_kind=='屏显' and new_who in ('屏显','屏幕文字','画面文字'):
                left[i]=right[i]
            elif kind!=new_kind:
                print(f'待核 {key} 第{i+1}处用途变化 {kind}→{new_kind}「{words}」')
                warnings=True
                if who==new_who:
                    left[i]=right[i]  # 用途已定位，省去重复的文字差异
            elif who==new_who and (voice,refs)!=(new_voice,new_refs):
                # 完整分镜可把来源单列在镜头的原声复用栏。独立剧本没有该栏。
                if not script_only and voice==new_voice and kind=='原声复用' and refs and not new_refs:
                    print(f'[WARN] {key} 第{i+1}处请从分镜核对原声来源 {"、".join(refs)}')
                    left[i]=right[i]
                    continue
                for name, old, new in [('发声方式',voice,new_voice),('原声来源',refs,new_refs)]:
                    if old!=new:
                        print(f'待核 {key} 第{i+1}处{name}变化 {"、".join(old) or "未标"}→{"、".join(new) or "未标"}「{words}」')
                warnings=True
                left[i]=right[i]
        count += len(left)
        diff = difflib.SequenceMatcher(None, left, right, autojunk=False)
        for tag, i, j, k, n in diff.get_opcodes():
            if tag != 'equal':
                print(f'待核 {key} 原话候选 {i+1} 起', left[i:j][:2], '对应', right[k:n][:2])
                warnings = True
    print('署名台词或文字候选', count, '处。人工补核未识别台词、载体、演法及声源疑点。')
    if not count:
        print('[WARN] 未识别任何可对照台词',file=sys.stderr)
    return warnings


def check_links(path, text):
    for _, url in LINK.findall(text):
        if '://' in url:
            continue
        name, _, anchor = unquote(url).partition('#')
        target = (path.parent / name) if name else path
        require(target.is_file(), f'{path.name} 引用失效 {url}')
        if anchor and target.suffix == '.md':
            page = read(target)
            ids = ANCHOR.findall(page)
            # 支持常见的中文及带空格标题，复杂标点或重名标题仍建议使用显式锚点。
            for title in re.findall(r'^#{1,6}[ \t]+(.+)$', page, re.M):
                cleaned = re.sub(r'[^\w\s-]', '', title.strip().lower())
                ids.append(re.sub(r'\s+', '-', cleaned))
            require(ids.count(anchor.lower()) == 1 or (anchor != anchor.lower() and ids.count(anchor) == 1), f'锚点缺失或重复 {url}')


class Scenes(list):
    """迭代仅给本次正文，索引及邻场接点保留全局位置。"""
    def __init__(self, pairs, entries):
        super().__init__(pairs)
        self.entries = entries
        self.order = list(entries)
        self.joins = {}
        self.next_key = None


def index_of(folder):
    overview = read(folder/'00-导演总览.md')
    entries = {}
    for line in section(overview, '场次索引').splitlines():
        if not re.match(r'^\s*[-*]\s+场', line):
            continue
        key = line.strip().split()[1]
        links = LINK.findall(line)
        require(key not in entries and len(links)==2, f'{key} 索引重复或缺剧本、场稿链接')
        path = (folder/unquote(links[1][1].split('#')[0])).resolve()
        require(path.parent == (folder/'逐场导演稿').resolve() and path.suffix == '.md', '场稿路径错误')
        entries[key] = (links[0][1],path,'〔精盲测〕' in line)
    require(entries,'总览缺场次')
    require(len({e[1] for e in entries.values()})==len(entries),'场稿路径重复')
    return overview,entries


def shots_of(text):
    return list(chunks(section(text,'分镜'),re.compile(r'^###\s+[^\n]*$',re.M)))


def edge(path,key,side):
    text=''
    try:
        text = read(path)
        require(re.match(r'^#\s+'+re.escape(key)+r'(?=\s|$)',text),'场标识不符')
        parts = shots_of(text)
        require(parts,'尚未成稿')
        header,body = parts[0 if side=='入镜' else -1]
        m = TITLE.fullmatch(header[0])
        require(m and int(m[1])==(1 if side=='入镜' else len(parts)), '镜号错误')
        data = {hit[1]:value.strip() for hit,value in chunks(body,FIELD)}
        require(data.get(side) and data.get('接续'),'接点缺失')
        return (key,int(m[1]),Decimal(m[2]),data,None,body)
    except (OSError,ValueError) as exc:
        why = '尚未成稿' if isinstance(exc,FileNotFoundError) or ('分镜' in str(exc) and not re.search(r'^##\s+分镜\s*$',text,re.M)) else '接点异常 '+str(exc)
        print(f'[WARN] {key} {side} {why}，待整集联核',file=sys.stderr)
        return f'{key} {side} {why}（待整集联核）'


def load(folder, full, target_scene=None, *, deriving=False):
    single = folder.is_file()
    require(not single or not (full or target_scene), '完整或单场模式需要传入集目录')
    play = folder if single else folder/'01-导演版可拍剧本.md'
    script = read(play)
    pairs = sections(script)
    require(len(dict(pairs)) == len(pairs), '场次编号重复，请保留续场标识')
    require(target_scene is None or target_scene.strip(),'原场号不能为空')
    if target_scene:
        pairs = [pair for pair in pairs if pair[0]==target_scene]
    require(pairs and all(v for _,v in pairs), '缺少场次或正文为空，请核完整原场号 '+(target_scene or ''))
    check_links(play,pairs[0][1] if target_scene else script)
    if single:
        return pairs,'',[]
    overview,entries = index_of(folder)
    main = folder/'00-导演总览.md'
    common = section(overview, '共用条件')
    if target_scene:
        require(target_scene in entries,'总览没有这个场次，请保留续场标识')
        check_links(main,common)
    else:
        check_links(main,overview.replace('](02-剪辑切点.md)',']') if deriving else overview)
        require(list(entries)==[k for k,_ in pairs],'场次索引与剧本顺序不一致')
    require('无背景音乐' in common, '共用条件缺少无背景音乐要求')
    section(overview, '导演构思')
    scenes = Scenes(pairs,entries)
    if target_scene and full:
        pos=scenes.order.index(target_scene)
        for ix,side in ((pos-1,'出镜'),(pos+1,'入镜')):
            if 0<=ix<len(entries):
                other=scenes.order[ix]
                scenes.joins[side]=edge(entries[other][1],other,side)
                if side=='入镜':
                    scenes.next_key=other
    records = []
    for key,_ in pairs:
        url,path,_ = entries[key]
        title, _, anchor = unquote(url).partition('#')
        require((folder/title).resolve()==play.resolve() and anchor, f'{key} 剧本链接异常')
        after = script.partition(f'<a id="{anchor}"></a>')[2].lstrip()
        match = SCENE.match(after)
        require(match and match[1]==key, f'{key} 锚点未对准本场')
        if target_scene:
            check_links(main,f'[本场]({url})')
        text = read(path)
        check_links(path, text)
        require(re.match(r'^#\s+'+re.escape(key)+r'(?=\s|$)',text), f'{path.name} 场标识不符')
        site=section(text,'现场')
        section(text,'排演')
        if not full:
            continue
        parts = shots_of(text)
        require(parts,f'{key} 缺镜头')
        for expected, (header, body) in enumerate(parts, 1):
            m = TITLE.fullmatch(header[0])
            require(m and int(m[1]) == expected, f'{key} 镜号或时长错误 {header[0]}')
            label = f'{key} 镜{m[1]}'
            seconds = Decimal(m[2])
            require(seconds > 0, label+' 时长必须为正')
            fields = list(chunks(body, FIELD))
            data = {hit[1]: value.strip() for hit, value in fields}
            require(len(fields) == len(data) == 9 + ('剪辑' in data) and list(data)[-1] == '初看', label+' 字段缺失、重复或初看未放在末尾')
            require(all(v and v not in ('同上','同前镜','略','待填') for v in data.values()), label+' 字段空或无法独立理解')
            require(data['初看'] in ('继续','截止'), label+' 初看标记错误')
            picture, sound = (data[k].split(SEP) for k in ('画面','声音'))
            require(len(picture) == len(sound) and all(v.strip() for v in picture+sound), label+' 分段未对齐')
            require(not any(re.search(r'^\s*(?:\*\*|#|<!--)', v, re.M) for v in picture+sound), label+' 初看内容混入字段或注释')
            records.append((key, int(m[1]), seconds, data, site, body))
    if full:
        if all('剪辑' in row[3] for row in records):
            edit_list(records,scenes.next_key)
        if not target_scene:
            require(records and records[-1][3]['初看']=='截止','末镜未截止')
            if not deriving:
                total=sum(row[2] for row in records)
                listed=re.findall(r'^预计总时长\s*(\d+(?:\.\d+)?)\s*秒[。 \t]*$',overview,re.M)
                require(len(listed)==1 and Decimal(listed[0])==total,f'预计总时长缺失或不符，应为 {total} 秒')
    return scenes, common, records


def edit_list(records, next_key=None):
    """从单一采用稿派生画面切点，不以素材长度代替成片长度。"""
    start = Decimal(0)
    result = []
    footage = Decimal(0)
    for i, (scene, number, duration, data, _, _) in enumerate(records):
        label = f'{scene} 镜{number:02d}'
        fields = [s.strip() for s in data.get('剪辑', '').split('｜')]
        require(len(fields) == 5 and all(fields), label+' 缺剪辑交接，需方法、画接、声接、头留、尾留五项')
        method, match, sound, head, tail = fields
        points = [s.strip() for s in match.split('→')]
        require(len(points) == 2 and all(points), label+' 画接应写切出 → 接入')
        last = i == len(records)-1 and not next_key
        require((points[1] == '片终') == last, label+' 只有末镜接入片终')
        require((method == '收束') == last, label+' 只有末镜使用收束')
        handles = []
        for key, entry in (('头留', head), ('尾留', tail)):
            m = re.fullmatch(key + r'\s*(\d+(?:\.\d+)?)\s*秒\s*(\S.*)', entry)
            require(m and Decimal(m[1])>0, label+' '+key+'需正数秒和覆盖的动作或状态')
            handles.append(Decimal(m[1]))
        end = start + duration
        needed = duration + sum(handles)
        footage += needed
        following = '片终' if last else next_key+' 镜01' if i==len(records)-1 else f'{records[i+1][0]} 镜{records[i+1][1]:02d}'
        result.append(f'## {label} → {following}　成片 {start}–{end} 秒\n'
                      f'{method}｜{match}｜{sound}\n\n'
                      f'本镜{head}，{tail}。建议画面素材至少 {needed} 秒，'
                      f'按此方案取素材 {handles[0]}–{handles[0]+duration} 秒。')
        start = end
    return (f'预计成片 {start} 秒，逐镜画面建议共 {footage} 秒（含头尾，不含备选）。'
            '素材区间从每条建议素材的开头算起，实际以表演落点为准。\n\n' + '\n\n'.join(result))


def groups(records):
    result, group = [], []
    for seq, (key, number, sec, data, _, _) in enumerate(records, 1):
        pieces = list(zip(data['画面'].split(SEP), data['声音'].split(SEP)))
        for i, (picture, sound) in enumerate(pieces, 1):
            code = f'{seq:04d}.{i}'
            duration = f'全镜{sec}秒' if len(pieces) > 1 else f'{sec}秒'
            group.append((f'{code} {duration}\n{picture.strip()}\n{sound.strip()}', f'{code} {key} 镜{number:02d}'))
            if i < len(pieces) or data['初看'] == '截止':
                result.append(group)
                group = []
    return result


def extract(scenes, common, records, scene, shot):
    ix = next((i for i, row in enumerate(records) if row[:2] == (scene, shot)), None)
    require(ix is not None, '没有该镜，请核对原场号含续字和场内镜号')
    key, number, sec, data, site, body = records[ix]
    print(f'# {key} 镜{number:02d} 交接材料｜{sec}秒\n\n## 共用条件\n'+common)
    print('\n## 场况与素材\n'+site)
    print('\n## 对应场次原戏，供提取相关段落\n'+dict(scenes)[key])
    print('\n## 本镜\n'+body.rsplit('**初看**', 1)[0].strip())
    print('\n## 相邻接点，仅作接续依据')
    for j, label in ((ix-1, '出镜'), (ix+1, '入镜')):
        item = records[j] if 0 <= j < len(records) else getattr(scenes,'joins',{}).get(label)
        if isinstance(item,str):
            print(item)
        elif item:
            k, n, _, d, _, _ = item
            print(f'{k} 镜{n:02d} {label} {d[label]}')
            if '剪辑' in d:
                if ix > j:
                    print('上一镜切到本镜（头尾量属上一镜） '+d['剪辑'])
                elif len(d['剪辑'].split('｜')) == 5:
                    print('下一镜入点前覆盖 '+d['剪辑'].split('｜')[3])
    print('独立制作与后期均无背景音乐，保留指定人声与音效。')


def pending_sound_issues(records, scenes):
    # 私有导演入口在装配和提取前也会查音乐。同一次加载只扫一次。
    return not getattr(scenes, 'sound_checked', False) and sound_warnings(records, scenes)


def sound_warnings(records, scenes):
    # 提醒复核文字中出现的候选，不推断实际声轨。
    warnings = False
    texts = [(key+' 剧本', body) for key, body in scenes]
    texts.extend((f'{key} 镜{n:02d} {field}', data[field])
                 for key, n, _, data, _, _ in records for field in ('声音', '制作', '剪辑') if field in data)
    for location, content in texts:
        text = re.sub(r'(?:无|不加|禁用|禁止|不使用|不用|不得加入)(?:任何)?\s*(?:背景音乐|配乐|BGM)', '', content, flags=re.I)
        if re.search(r'背景音乐|配乐|BGM|音乐响起|音乐渐入|音乐铺底|钢琴曲', text, re.I):
            print(f'待核 {location}中出现音乐相关描述，请确认无背景音乐',file=sys.stderr)
            warnings = True
    return warnings


def cut_document(records):
    return ('# 剪辑交接｜全片无背景音乐\n\n稿面估时，素材余量不计入成片。声音另按完整声源备料。\n\n'
            + edit_list(records) + '\n')


def viewing(records, scenes, mode):
    if mode=='group':
        return groups(records)
    # 暂时逐镜截止，沿用原始匿名化和全局编号，再按场或精测停点合并。
    flat=groups([(k,n,t,dict(d,初看='截止'),site,body) for k,n,t,d,site,body in records])
    result=[]
    batch=[]
    pieces=iter(v for g in flat for v in g)
    for i,(key,_,_,data,_,_) in enumerate(records):
        last=i+1==len(records) or records[i+1][0]!=key
        fine=mode=='smart' and scenes.entries[key][2]
        count=data['画面'].count(SEP)+1
        for j in range(count):
            batch.append(next(pieces))
            if ((j+1==count and last) or (mode=='smart' and j+1<count)
                    or (fine and data['初看']=='截止')):
                result.append(batch)
                batch=[]
    return result


def prior_sheet(text, records):
    """首次同步时反算旧时长。其余每个字须与派生格式一致。"""
    times=re.findall(r'^## .*　成片 ([\d.]+)–([\d.]+) 秒$',text,re.M)
    if len(times)!=len(records):
        return False
    try:
        old=[(k,n,Decimal(b)-Decimal(a),*rest) for (a,b),(k,n,_,*rest) in zip(times,records)]
        return cut_document(old).strip()==text.strip()
    except ArithmeticError:
        return False


def sync(folder,write,source=None):
    top=folder/'00-导演总览.md'
    sheet=folder/'02-剪辑切点.md'
    require(not top.is_symlink() and not sheet.is_symlink(),'派生文件不能是软链')
    original={path:path.read_bytes() if path.exists() else None for path in (top,sheet)}
    overview,entries=index_of(folder)
    try:
        scenes,_,records=load(folder,True,deriving=True)
        require(not pending_sound_issues(records,scenes),'须先核对音乐')
        derived=cut_document(records)
    except (OSError,ValueError) as exc:
        total=Decimal(0)
        done=0
        for key in entries:
            try:
                _,_,part=load(folder,True,key)
                require(all('剪辑' in x[3] for x in part),'缺剪辑')
                done+=1
                total+=sum(x[2] for x in part)
            except (OSError,ValueError) as problem:
                print(key,'待核',problem)
        print(f'已完成 {done}/{len(entries)} 场，局部 {total} 秒。未写入。')
        print('整集待核',exc,file=sys.stderr)
        return 2 if write or done==len(entries) else 0
    if source:
        if compare(read(source),scenes):
            print('原话不符，未写入。',file=sys.stderr)
            return 2
    else:
        print('未提供原稿，跳过原话比对')
    total=sum(r[2] for r in records)
    print(f'已完成 {len(entries)}/{len(entries)} 场，成片 {total} 秒')
    lines=list(re.finditer(r'^预计总时长[ \t　]*(\d+(?:\.\d+)?)[ \t　]*秒[。 \t]*$',overview,re.M))
    old=read(sheet) if original[sheet] is not None else ''
    if len(lines)!=1:
        print('总览需要唯一的预计总时长行，未写入。',file=sys.stderr)
        return 2
    m=lines[0]
    updated=overview[:m.start(1)]+str(total)+overview[m.end(1):]
    planned={top:updated,sheet:derived}
    before={top:overview,sheet:old}
    changed=[p for p in planned if before[p]!=planned[p]]
    if not changed:
        print('已同步，无差异。')
        return 0
    if not write:
        for path in changed:
            print(''.join(difflib.unified_diff(before[path].splitlines(True),planned[path].splitlines(True),
                                              path.name,'候选/'+path.name)),end='')
        print('预览，未写入。')
        return 0
    backup=Path(tempfile.mkdtemp(prefix='.同步备份-',dir=folder))
    print('备份目录',backup)
    for path,data in original.items():
        if data is not None:
            (backup/path.name).write_bytes(data)
    last=folder/'.上次同步切点'
    if sheet in changed and original[sheet] is not None and not (
            (last.is_file() and last.read_bytes()==original[sheet]) or prior_sheet(old,records)):
        (backup/'候选切点.md').write_text(derived,encoding='utf8')
        print('已有切点可能含手改，已另存候选，未替换。',file=sys.stderr)
        return 2
    def replace(path,data):
        with tempfile.NamedTemporaryFile(dir=folder,delete=False) as f:
            f.write(data)
        try:
            if path.is_file():
                os.chmod(f.name,path.stat().st_mode & 0o777)
            os.replace(f.name,path)
        finally:
            Path(f.name).unlink(missing_ok=True)
    saved=[]
    try:
        for path in changed:
            require((path.read_bytes() if path.exists() else None)==original[path],'同步期间文件已变化')
            data=planned[path].encode('utf8')
            if original[path] and b'\r\n' in original[path]:
                data=data.replace(b'\n',b'\r\n')
            if (original[path] or b'').startswith(b'\xef\xbb\xbf'):
                data=b'\xef\xbb\xbf'+data
            replace(path,data)
            saved.append(path)
        _,_,again=load(folder,True)
        require(read(sheet)==cut_document(again),'来源已变化，同步撤回')
        replace(last,sheet.read_bytes())
        print('已同步','、'.join(path.name for path in changed))
    except BaseException:
        for path in reversed(saved):
            if original[path] is None:
                path.unlink(missing_ok=True)
            else:
                replace(path,original[path])
        raise
    return 0


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    commands = cli.add_subparsers(dest='cmd', required=True)
    for name in ('source','audit','extract','view','map','cuts','sync'):
        c = commands.add_parser(name,allow_abbrev=False)
        c.add_argument('path', type=Path)
        if name=='sync':
            c.add_argument('--write',action='store_true')
            c.add_argument('--source',type=Path,help='同步前比对原稿，差异未核清时不写入')
        if name in ('audit','cuts'):
            c.add_argument('--source',type=Path)
            c.add_argument('--scene')
        if name in ('view','map'):
            c.add_argument('--mode',choices=['group','scene','smart'],default='group')
        if name == 'audit':
            c.add_argument('--mode', choices=['script','full'], required=True)
        if name == 'view':
            pick=c.add_mutually_exclusive_group(required=True)
            pick.add_argument('group', type=int, nargs='?')
            pick.add_argument('--连续',action='store_true',help='只读一次，回车取下一组，其他输入退出')
        if name == 'extract':
            c.add_argument('scene')
            c.add_argument('shot', type=int)
    args = cli.parse_args()
    if args.cmd == 'source':
        inventory(read(args.path))
        return 0
    if args.cmd=='sync':
        return sync(args.path,args.write,args.source)
    target=getattr(args,'scene',None)
    # 独立初看不能经由合并终端日志带出来源、幕后身份或后场位置。
    with contextlib.redirect_stderr(io.StringIO()) if args.cmd=='view' else contextlib.nullcontext():
        scenes, common, records = load(args.path,args.cmd!='audit' or args.mode=='full',target,
                                      deriving=args.cmd in ('view','map'))
    if args.cmd=='cuts':
        if pending_sound_issues(records,scenes):
            return 2
        if args.source:
            with contextlib.redirect_stdout(sys.stderr):
                if compare(read(args.source),scenes,target):
                    return 2
    if args.cmd == 'audit':
        missing = [f'{key} 镜{n:02d}' for key,n,_,data,_,_ in records if '剪辑' not in data]
        if missing and len(missing) < len(records):
            print('待核 部分镜头缺剪辑栏', '、'.join(missing))
            return 2
        if missing:
            print('旧稿无剪辑栏，仅核旧格式。新版交付须运行 cuts。')
        elif not target and records and (args.path/'02-剪辑切点.md').exists():
            require(read(args.path/'02-剪辑切点.md').strip()==cut_document(records).strip(),
                    '剪辑切点单与逐场稿不一致，请核实改动并重新导出 cuts')
        print('结构通过', len(scenes), '场', len(records), '镜', sum(x[2] for x in records), '秒')
        issues = pending_sound_issues(records, scenes)
        if not args.source:
            print('未提供原稿，跳过原话比对')
        else:
            issues |= compare(read(args.source), scenes,target,script_only=args.mode=='script')
        if issues:
            return 2
    if args.cmd == 'cuts':
        print('单场预览，场内计时。\n'+edit_list(records,scenes.next_key) if target else cut_document(records),end='')
    if args.cmd == 'view':
        batch = viewing(records,scenes,args.mode)
        if args.连续:
            for group in batch:
                print('\n\n'.join(item[0] for item in group),flush=True)
                if sys.stdin.readline() != '\n':
                    return 0
            print('已结束')
        else:
            require(args.group > 0, '组号从 1 起')
            if args.group > len(batch):
                print('已结束')
            else:
                print('\n\n'.join(item[0] for item in batch[args.group-1]))
    if args.cmd == 'map':
        for n, batch in enumerate(viewing(records,scenes,args.mode), 1):
            print(n, ' '.join(item[1] for item in batch))
    if args.cmd == 'extract':
        extract(scenes, common, records, args.scene, args.shot)
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main())
    except (OSError, ValueError) as exc:
        print('核对失败', exc, file=sys.stderr)
        sys.exit(1)
