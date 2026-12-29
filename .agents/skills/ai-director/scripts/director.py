"""全能导演五节分镜核对、剪辑与独立初看。复用共用剧本工具，源文件只读。"""
import contextlib
import hashlib
import argparse
import importlib.util
from pathlib import Path
import re
import sys
import tempfile
from decimal import Decimal
from itertools import zip_longest
from functools import lru_cache

spec = importlib.util.spec_from_file_location(
    "_director_core", Path(__file__).resolve().parents[1]/"shared/scripts/director.py")
core = importlib.util.module_from_spec(spec)
spec.loader.exec_module(core)
# 对话以外的屏显也参与原稿核对，例如“屏幕亮起，显示…”。
core.SCREEN = re.compile(r'(?:屏幕(?:亮起[，,]?\s*)?(?:上)?(?:显示|显出|出现)|屏显|屏上(?:显示|显出|出现))(?:一行字)?[：:\s]*[“"]([^”"\n]+)[”"]')
section, LINK, unquote, require = core.section, core.LINK, core.unquote, core.require
HEADINGS = ("一、第一帧画面", "二、画面演变", "三、摄影与灯光", "四、声音", "五、剪辑切点")
HEADING = re.compile(r"^####[ \t]+([^\n]+)$", re.M)
CUT = re.compile(r"^(出镜|接续|剪辑|制作)[ \t　]+", re.M)
TURN = re.compile(r"> ([^：:\s、（）]+(?:（画外）)?)：(\S.*)")
CUE = re.compile(r"〔本镜第([1-9]\d*)句｜(画内|画外|旁白|内心|媒介)｜([^｜〔〕\n]+)｜([^｜〔〕\n]+)(?:｜(\d+(?:\.\d+)?)–(\d+(?:\.\d+)?)秒)?〕")


REUSE = re.compile(r"〔原声复用｜第([1-9]\d*)句｜([^〔〕\n]+)〕")
SOURCE = re.compile(r"(场[^/\s+]+)/(\d+)/([1-9]\d*)")
DISPLAY = re.compile(r"〔屏显｜([^〔〕\n]+)〕")


def audible(cue,turns):
    """初看只听到说法和原话，发声人的真实署名、编号、镜外指令留在导演稿。"""
    speaker,words = turns[int(cue[1])-1]
    mode,language,delivery = (v.strip() for v in cue.groups()[1:4])
    require(language and delivery and all(v not in {"无","待填","同上","略","待定","自然","正常","照读","自然地说"}
                                         for v in (language,delivery)), "每句需注明语言和可听见的具体读法")
    require(not (speaker.endswith("（画外）") and mode=="画内"), "画外署名与画内发声冲突")
    people = speaker.removesuffix("（画外）").split("+")
    require(all(people) and len(set(people))==len(people), "齐声者须按发声者分别署名且不重复")
    require(not (len(words)>1 and words in delivery), "读法不得重复整句原词")
    return delivery.rstrip("。")+"：“"+words+"”"



chunks = core.chunks


@lru_cache(maxsize=128)
def parse(body):
    """提取原文和结构化核对项。只在初看副本中将对白放回声音。"""
    parts = list(chunks(body, HEADING))
    require([m[1].strip() for m,_ in parts] == list(HEADINGS), "须按顺序写完整五节分镜")
    start = parts[0][0].start()
    meta = re.fullmatch(r"\*\*原戏\*\*\s+([^\n]+)\n\*\*使用素材\*\*\s+([^\n]+)", body[:start].strip())
    require(meta, "镜头开头须有原戏、使用素材两行")
    source, assets = (s.strip() for s in meta.groups())
    ids = assets.split("、")
    require(assets=="无" or (len(set(ids))==len(ids) and "无" not in ids and
            all(re.fullmatch(r"[\w.-]+",v) for v in ids)), "素材用唯一编号、顿号或无")
    first, visual, lens, audio, tail = [v for _,v in parts]
    end = re.search(r"^\*\*初看\*\*[ \t　]+(截止|继续)$",body,re.M)
    require(end and end.end()==len(body), "末行须为初看 继续或截止")
    raw = body[start:end.start()].rstrip()
    require("**初看**" not in raw and "<!--" not in raw, "正文混入标记")
    cuts = list(chunks(tail.split("**初看**")[0],CUT))
    require([m[1] for m,_ in cuts]==["出镜","接续","剪辑","制作"] and cuts[0][0].start()==0,
            "剪辑切点须依次写出镜、接续、剪辑、制作")
    turns, images, sounds = [], [], []
    image_parts, sound_parts = visual.split(core.SEP), audio.split(core.SEP)
    require(len(image_parts)==len(sound_parts),"画面与声音分段未对齐")
    for image,sound in zip(image_parts,sound_parts):
        visible = []
        first_word = len(turns)+1
        for line in image.splitlines():
            if line.lstrip().startswith((">", "＞")):
                turn = TURN.fullmatch(line.rstrip())
                require(turn, "对白须单独写为 > 姓名：原话")
                turns.append(turn.groups())
            else:
                visible.append(line)
        sound = REUSE.sub("",sound)
        cues = list(CUE.finditer(sound))
        require([int(c[1]) for c in cues]==list(range(first_word,len(turns)+1)) and
                "〔本镜" not in CUE.sub("",sound), "每句须有发声方式、语言、读法，序号不能漏、重复、倒序或跨越初看分段")
        require(not re.search(r'[：:]\s*[“"]',CUE.sub("",sound)), "原话只放画面演变，声音使用对白序号")
        images.append(DISPLAY.sub(r"\1","\n".join(visible)).strip())
        sounds.append(CUE.sub(lambda m: audible(m,turns),sound).strip())
    fields = {"原戏":source, "入镜":first, "画面":core.SEP.join(images),
              "声音":core.SEP.join(sounds), "拍法":lens,
              **{m[1]:v for m,v in cuts}, "初看":end[1]}
    windows = [(Decimal(c[5]),Decimal(c[6])) if c[5] else None for c in CUE.finditer(audio)]
    reuse = {}
    for mark in REUSE.finditer(audio):
        i=int(mark[1])
        require(i<=len(turns) and i not in reuse and all(SOURCE.fullmatch(v) for v in mark[2].split("+")),
                "原声复用须指向本镜唯一句号与来源 场号/镜号/句序")
        reuse[i]=mark[2]
    require("〔原声复用" not in REUSE.sub("",audio) and "〔屏显" not in DISPLAY.sub("",visual),
            "屏显或原声复用标记不完整")
    require(reuse or not re.search("原声复用|不合成对白",audio) or not turns,
            "有对白时按句标明原声复用来源，不可整镜跳过对白")
    return fields, {"使用素材":assets, "五节正文":raw, "对白":turns, "发声区间":windows,
                    "原声复用":reuse, "屏显":DISPLAY.findall(visual),
                    "合成对白":[v for i,v in enumerate(turns,1) if i not in reuse]}


def shot_fields(text,pattern):
    # 限于私有模块实例的字段读取。共用工具仍持有原始正文，extract 可原样提取。
    if pattern is not core.FIELD:
        yield from chunks(text,pattern)
        return
    try:
        fields,_ = parse(text)
    except ValueError as exc:
        raise ValueError(f"{text.splitlines()[0][:65] if text else '空镜稿'}　{exc}") from exc
    for name,value in fields.items():
        yield {1:name},value


core.chunks = shot_fields


read_project = core.load


def spoken(name,text,where):
    # 连续同一声源允许分句、跨镜或跨场续说。所有字、标点和空格保持原样。
    who = name.removesuffix("（画外）").replace("、","+")
    for ch in text:
        yield who,ch,where


def audit_lines(scenes,records):
    """比对已采用的可拍剧本与逐镜实说。屏显、演法说明不当对白。"""
    expected=[]
    visible={}
    for scene,_,_,data,_,_ in records:
        visible.setdefault(scene,[]).extend([data["入镜"],data["画面"]])
    repeats=[]
    for scene,body in scenes:
        for who,words,kind in core.quoted_lines(body):
            if kind=='屏显':
                require(any(words in shot for shot in visible.get(scene,[])),f"{scene} 分镜缺原屏显「{words}」")
                continue
            if kind=='原声复用':
                repeats.append((len(expected),words))
            expected.extend(spoken(who,words,scene+" 可拍剧本"))
    actual=[]
    replayed=[]
    for scene,number,_,data,_,_ in records:
        for n,(who,text) in enumerate(data["对白"],1):
            if n in data.get("原声复用",{}):
                replayed.append((len(actual),text))
            actual.extend(spoken(who,text,f"{scene} 镜{number:02d} 第{n}句"))
    require(all(v in replayed for v in repeats),"剧本已指定原声复用，须按句标注来源，禁止重复合成")
    def describe(unit):
        return f"{unit[2]} {unit[0]}「{unit[1]}」" if unit else "已结束"
    for i,(left,right) in enumerate(zip_longest(expected,actual),1):
        if not left or not right or left[:2]!=right[:2]:
            raise ValueError(f"整集对白第{i}字不一致，预期 {describe(left)}，实说 {describe(right)}。"
                             "核对署名、断字、漏句与重放。可拍剧本用独立的 姓名：“原话” 行，屏显另写。")


def check_dialogue(folder,scenes,records):
    try:
        audit_lines(scenes,records)
        return
    except ValueError as exc:
        # 仅当局部对白错位时核对切口。须有同一说者跨场连说的实际证据。
        if not scenes.joins or '对白第' not in str(exc):
            raise
        error=exc
    play=dict(core.sections(core.read(folder/'01-导演版可拍剧本.md')))
    boundaries={}
    for side,edge in scenes.joins.items():
        if isinstance(edge,str) or edge[0] not in play:
            continue
        name,n,t,fields,site,body=edge
        data=dict(fields,**parse(body)[1])
        turns=data['对白']
        edge_turns=records[0 if side=='出镜' else -1][3]['对白']
        if not (turns and edge_turns):
            continue
        a,b=(turns[-1],edge_turns[0]) if side=='出镜' else (edge_turns[-1],turns[0])
        speaker=a[0].removesuffix('（画外）')
        if speaker!=b[0].removesuffix('（画外）'):
            continue
        whole=a[1]+b[1]
        boundary=None
        # 只借接点上的一段。不借其他已完整说完的句子掩盖漏词。
        for key in (scenes[0][0],name):
            lines=[(who,words) for who,words,kind in core.quoted_lines(play[key]) if kind!='屏显']
            if not lines:
                continue
            at_end=(side=='出镜')==(key==name)
            m=lines[-1 if at_end else 0]
            if m==(speaker,whole):
                first,second=(a[1],b[1])
                if key==name:
                    boundary=first if side=='入镜' else second
                    boundaries[side]=(speaker,boundary,False)
                else:
                    boundary=first if side=='出镜' else second
                    boundaries[side]=(speaker,boundary,True)
    if not boundaries:
        raise error
    checked=list(records)
    revised=list(scenes)
    for side,(speaker,words,extra) in boundaries.items():
        before=side=='出镜'
        if extra:
            fragment=(side,0,None,{'入镜':'','画面':'','对白':[(speaker,words)]},None,None)
            checked.insert(0 if before else len(checked),fragment)
        else:
            sentence=f'{speaker}：“{words}”'
            revised.insert(0 if before else len(revised),(side,sentence))
    audit_lines(revised,checked)
    print('[WARN] 已核跨场续句，整集再联核',file=sys.stderr)


def source_audio(scenes,records):
    # 引用另一场只读指定镜。保留采用声轨版本和读法的变化，不能将录音再次当成新对白。
    index={(k,n):data for k,n,_,data,_,_ in records}
    for key,n,_,data,_,_ in records:
        versions={}
        for i,refs in data['原声复用'].items():
            heard=[]
            cues=[]
            for ref in refs.split('+'):
                name,number,turn=SOURCE.fullmatch(ref).groups()
                number,turn=int(number),int(turn)
                require(name in scenes.entries and number>0,'原声来源不存在 '+ref)
                original=index.get((name,number))
                if original is None:
                    path=scenes.entries[name][1]
                    page=core.read(path)
                    require(re.match(r'^#\s+'+re.escape(name)+r'(?=\s|$)',page),'来源场次不符 '+ref)
                    parts=core.shots_of(page)
                    require(number<=len(parts),'来源镜号不存在 '+ref)
                    head,body=parts[number-1]
                    title=core.TITLE.fullmatch(head[0])
                    require(title and int(title[1])==number,'来源镜号错误 '+ref)
                    original=parse(body)[1]
                require(turn<=len(original['对白']) and turn not in original['原声复用'],'来源句缺失或再次引用 '+ref)
                who,words=original['对白'][turn-1]
                heard.extend(spoken(who,words,ref))
                cues.append(original['五节正文'].split('#### 四、声音',1)[-1].split('#### 五、',1)[0])
            require([x[:2] for x in heard]==[x[:2] for x in spoken(*data['对白'][i-1],key)],f'{key} 镜{n:02d} 原声来源说者或文字不符 {refs}')
            versions[i]=hashlib.sha256('\n'.join(cues).encode()).hexdigest()[:12]
            print(f'[WARN] {key} 镜{n:02d} 第{i}句复用 {refs}，后期核对源音，勿再合成',file=sys.stderr)
        data['原声版本']=versions


def guard(label,data,site,common,seconds):
    registry=common+'\n'+site
    known=set(re.findall(r"(?:【|^\s*\|\s*`?)([\w.-]+)(?=】|`?\s*\|)",registry,re.M))
    tables=re.findall(r"^素材白名单[：:]\s*(.+)$",registry,re.M)
    for line in tables:
        known.update(re.split(r"[\s、,，]+",line))
    if not tables:
        known.update(re.findall(r"(?<![A-Za-z0-9])([RACP]\d+)(?![A-Za-z0-9])",registry))
    for name in data['使用素材'].split('、'):
        if name!='无' and name not in known:
            require(not tables,label+' 素材未列入白名单 '+name)
            print('[WARN]',label,'素材未登记',name,file=sys.stderr)
    windows=data['发声区间']
    total=0
    for i,((_,words),window) in enumerate(zip(data['对白'],windows),1):
        if i in data['原声复用']:
            continue
        length=sum(c.isalnum() for c in words)
        total+=length
        if not window:
            continue
        duration=window[1]-window[0]
        rate=length/duration
        if rate>Decimal('4.5'):
            degree='重点复排' if rate>=Decimal('6.5') else '试读确认'
            print(f'[WARN] {label} 第{i}句约{length}字/{duration}秒，语速{rate:.1f}字/秒，平速缺{length/Decimal("3.5")-duration:.2f}秒，{degree}',file=sys.stderr)
    if None in windows and total/seconds>Decimal('4.5'):
        print(f'[WARN] {label} 整镜粗估语速{total/seconds:.1f}字/秒，请核净发声时间',file=sys.stderr)


def load(folder,full,target_scene=None,*,deriving=False):
    scenes,common,records = read_project(folder,full,target_scene,deriving=deriving)
    for key,n,sec,data,site,body in records:
        data.update(parse(body)[1])
        last=Decimal(0)
        for index,window in enumerate(data["发声区间"],1):
            if window:
                start,end=window
                require(last<=start<end<=sec, f"{key} 镜{n:02d} 第{index}句发声区间倒序或越出镜长")
                last=start
        guard(f'{key} 镜{n:02d}',data,site,common,sec)
    if full:
        check_dialogue(folder,scenes,records)
        source_audio(scenes,records)
        if core.sound_warnings(records,scenes):
            raise ValueError("音乐相关内容未核清，禁止交付含背景音乐的稿件")
        scenes.sound_checked=True
    if __name__ == "__main__" and sys.argv[1] in ('audit','cuts') and gate.verify_beats:
        from 节拍 import project
        original = None
        if gate.source:
            parts = core.sections(core.read(gate.source))
            require(len(parts)==len(dict(parts)) and parts, '原稿缺场次或场号重复')
            original = dict(parts)
        project(folder,scenes,records,original)
    return scenes,common,records


core.load = load
original_groups = core.groups


def with_opening(records):
    """只把可见起幅放进本镜首段。后续分段不重复起幅，也不回写原稿。"""
    items=[]
    for key,n,sec,data,site,body in records:
        opening=data["入镜"].strip()
        require(core.SEP not in opening and not re.search(r"(?m)^\s*(?:\*\*|#|<!--|>|＞)",opening),
                f"{key} 镜{n:02d} 起幅只写观众能见的画面")
        picture=data["画面"]
        if not picture.startswith(opening):
            picture=opening+"\n"+picture
        items.append((key,n,sec,dict(data,画面=picture),site,body))
    return original_groups(items)


core.groups = with_opening


# 只有显式交来采用稿时才启用。原稿与采用稿之间允许表演标点变化，
# 采用稿、导演版、五节原镜之间仍由原有工具逐字核对。
SCENE_FILE = re.compile(r'(\d+)场([A-Za-z续]*)-最终可拍剧情\.md')
SCENE_HEAD = re.compile(r'^(?:#{1,3}[ \t　]+)?(场[零〇一二两三四五六七八九十百\d]+[A-Za-z续]*|(?:第\s*)?\d+\s*场[A-Za-z续]*)(?=[\s｜|]|$).*$', re.M)
BEAT_MARK = re.compile(r'(?<!\d)[，,]|[，,](?!\d)|[。？！?!、…—]')


def scene_id(label):
    """把中文场号与分场文件编号对应，保留续场及字母。"""
    match = re.fullmatch(r'(?:场|第\s*)?([零〇一二两三四五六七八九十百\d]+)\s*场?([A-Za-z续]*)',label)
    if not match:
        return label
    number, suffix = match.groups()
    number = number.replace('两','二').replace('〇','零')
    for i,ch in enumerate('零一二三四五六七八九'):
        number = number.replace(ch,str(i))
    total = 0
    for unit, multiplier in [('百',100),('十',10)]:
        if unit in number:
            prefix,number = number.split(unit,1)
            total += int(prefix or '1') * multiplier
    return total + int(number or '0'), suffix


def adopted_scenes(path):
    """读取一个集目录或指定成稿。顺序由原稿或导演版的场次索引确定。"""
    files = sorted(path.glob('*场*-最终可拍剧情.md')) if path.is_dir() else [path]
    result = {}
    for file in files:
        text = core.read(file)
        parts = list(chunks(text,SCENE_HEAD))
        tag = SCENE_FILE.fullmatch(file.name)
        if path.is_dir():
            require(tag, f'分场文件名不明确，请选定正式稿 {file}')
        if tag:
            require(len(parts)<=1, f'分场文件含多个场头 {file}')
            key = (int(tag[1]),tag[2])
            if parts:
                require(scene_id(parts[0][0][1])==key, f'场头与分场文件名不符 {file}')
            rows = [(key, parts[0][1] if parts else text.strip())]
        else:
            rows = [(scene_id(head[1]),body) for head,body in parts]
        require(rows, f'未识别到采用稿场次 {file}')
        for key,body in rows:
            require(body and key not in result, f'采用稿正文为空或场号重复 {file}')
            result[key] = body
    require(result, f'没有找到最终可拍剧情 {path}')
    return result


def protected_words(body):
    for who,words,kind,voice,refs in core.candidates(body,True):
        if kind=='对白':
            words = BEAT_MARK.sub('',words)
        yield who,words,kind,voice,refs


def adopted_text(path, original, play, target=None):
    adopted = adopted_scenes(path)
    baseline = core.sections(core.read(original or play))
    require(baseline,'原稿或导演版缺少场号，需按场对齐')
    ids = [scene_id(label) for label,_ in baseline]
    require(len(ids)==len(set(ids)),'来源场号重复，请区分续场或字母尾标')
    if not target:
        require(set(adopted).issubset(ids),'采用稿中有无法匹配的场次，请核对集号与场次')
    if not original:
        print('未提供原稿，仅按采用稿核对，原词与指定停顿需另核。',file=sys.stderr)
    output, fallback = [], []
    used = 0
    for (label,before),key in zip(baseline,ids):
        if target and label!=target:
            continue
        if key not in adopted:
            require(original and not target,f'{label} 缺少对应的采用稿')
            fallback.append(label)
            after = before
        else:
            used += 1
            after = adopted[key]
            if original:
                left,right = protected_words(before),protected_words(after)
                for i,(old,new) in enumerate(zip_longest(left,right),1):
                    require(old==new, f'{label} 第{i}处原词、说者、屏显或声源与采用稿不同，请核对后再交接')
        output.append(f'## {label}\n\n{after}\n')
    require(used,'本次范围没有匹配的采用稿，请核对场号')
    if fallback:
        print('以下场次没有采用稿，按原稿严格核对：'+'、'.join(fallback),file=sys.stderr)
    return '\n'.join(output)


def run():
    global gate
    # 只有采用稿模式才临时合场。交给原有核对路径，原文件不动。
    with contextlib.ExitStack() as stack:
        if sys.argv[1:2] in (['audit'],['cuts'],['sync']):
            if {'-h','--help'}.intersection(sys.argv):
                print('--adopted <最终可拍剧情目录或采用稿.md> 按场对齐。可同时传 --source 原稿核对用词。')
            elif any(arg.split('=',1)[0]=='--adopted' for arg in sys.argv[2:]):
                opts = argparse.ArgumentParser(add_help=False,allow_abbrev=False)
                opts.add_argument('project',type=Path)
                opts.add_argument('--adopted',type=Path,required=True)
                opts.add_argument('--source',type=Path)
                opts.add_argument('--scene')
                opts.add_argument('--mode')
                args,rest = opts.parse_known_args(sys.argv[2:])
                play = args.project if args.project.is_file() else args.project/'01-导演版可拍剧本.md'
                text = adopted_text(args.adopted,args.source,play,args.scene)
                merged = Path(stack.enter_context(tempfile.TemporaryDirectory()))/'采用稿.md'
                merged.write_text(text,encoding='utf-8')
                sys.argv[2:] = [str(args.project),*rest,'--source',str(merged)]
                if args.mode is not None:
                    sys.argv.extend(['--mode',args.mode])
                if args.scene is not None:
                    sys.argv.extend(['--scene',args.scene])
        # 私有取证仅在显式开关下启用。共享剧本入口不读私有目录。
        if sys.argv[1:2] in (['audit'],['cuts']):
            if {'-h','--help'}.intersection(sys.argv):
                print('私有验收选项 --verify-beats 核对整集节拍证据。日常不读取取证目录。')
            opts=argparse.ArgumentParser(add_help=False,allow_abbrev=False)
            opts.add_argument('--verify-beats',action='store_true')
            opts.add_argument('--source',type=Path)
            opts.add_argument('--仅结构',action='store_true')
            gate, rest=opts.parse_known_args()
            if gate.verify_beats:
                require(not gate.仅结构 and not any(x.split('=')[0]=='--scene' for x in rest),'强验需全量，不与--scene或--仅结构合用')
            if gate.仅结构:
                require(sys.argv[1]=='audit','仅结构不能交付或导出剪辑单')
                print('--仅结构 已弃用。仅核原有结构，未签收武器库调用，不得作为交付验收。',file=sys.stderr)
            sys.argv[1:]=rest
            if gate.source:
                sys.argv.extend(['--source',str(gate.source)])
        return core.main()


if __name__ == "__main__":
    try:
        sys.exit(run())
    except (OSError,ValueError) as exc:
        sys.exit(str(exc))
