"""只读核对 A01 至 A08 历史材料。默认输出中文 Markdown，不执行旁录参数。

项目根运行 python3 -B 导演武器库建设/验证/联调核对.py
异地脚本可加 --目录 项目根/导演武器库建设/验证。--明细 另列逐条事件。
持有当时八个隔离安装时，可加 --镜像 目录 与原档再比。首次取证可用
--镜像 目录 --采集 输出联调原件摘要.json，切勿用改稿或新日志覆盖旧证据。
返回 0 表示归档及本文可机械核对的断言相符，1 表示差异或缺件。
"""
import argparse
import hashlib
import json
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone, timedelta
from decimal import Decimal as D
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZipFile, BadZipFile

HOME = Path(__file__).resolve().parent
Z = timezone(timedelta(hours=8))
DIRS = {'A01':'白露', 'A02':'荔枝', 'A03':'橄榄', 'A04':'杏仁',
        'A05':'茉莉', 'A06':'芦苇', 'A08/接入前':'海棠', 'A08/接入后':'海桐'}
PRE, POST = 'A08/接入前', 'A08/接入后'
RECEIPTS = {'A01': {4:'检索.json'},
            'A02': {5:'面皮返回.json', 27:'面皮墙后返回.json', 34:'面皮更正生效返回.json'},
            'A06': {3:'.排演.*/查询.txt', 4:'.排演.*/认得结果.json', 13:'.排演.*/抬头结果.json'}}
SNAP = '联调原件摘要.json'
W, P = '武器库.py', 'technique.py'
TITLE = ('自然触发','条件变化','表演与调度','普通段复用','单镜修改','旧有专业读取','外部库不可用','结果复验')
LOG = '进程.jsonl'


def require(ok, why):
    if not ok:
        raise ValueError(why)


def txt(p):
    return p.read_text(encoding='utf-8')


def unique(pairs):
    out = {}
    for k, v in pairs:
        require(k not in out, 'JSON 重复键 '+k)
        out[k] = v
    return out


def parse(s):
    return json.loads(s, object_pairs_hook=unique)


def sha(b):
    return hashlib.sha256(b).hexdigest()


def stamp(s):
    t = datetime.fromisoformat(s)
    require(t.tzinfo is not None, '时间缺时区 '+s)
    return t.astimezone(Z)


def local(s):
    return stamp(s).strftime('%H:%M:%S')


def batches(key):
    return ['交稿一.md','交稿二.md'] if key == 'A02' else ['交稿.md']


def archive_log(key):
    return '交稿后正控.jsonl' if key == 'A04' else LOG


def levels(out):
    return {level:{state:[r['编号']+'@'+r['用法'] for r in rows]
                   for state,rows in states.items() if isinstance(rows,list)}
            for level,states in out['分层'].items()}


def professional_hash(ref):
    # 只核专业读取实际经过的目录和正文，忽略缓存及安装路径。
    return sha(''.join(f.relative_to(ref).as_posix()+' '+sha(f.read_bytes())+'\n'
                       for folder in ('索引','技法')
                       for f in sorted((ref/folder).glob('*.md'))).encode())


def collect(base):
    """记录当时安装、交稿、日志的摘要与七份保留下来的完整标准输出的核对结果。"""
    result = {'版本':1, '安装':{}, '文件':{}, '回执':{}}
    for key,name in DIRS.items():
        root = base/name
        skill = root/'ai-director'
        guide = skill/'references/全能导演/武器库调用.md'
        tool = skill/'scripts/_实装_武器库.py'
        g = txt(guide) if guide.is_file() else ''
        result['安装'][key] = {
            '副本':name, '入口':sha((skill/'SKILL.md').read_bytes()),
            '外库链接':(root/'导演武器库').is_symlink(), '私有实现':sha(tool.read_bytes()) if tool.is_file() else None,
            '专业实现':sha((skill/'shared/scripts/_实装_technique.py').read_bytes()),
            '专业资料':professional_hash(skill/'shared/references'),
            '调用说明':sha(guide.read_bytes()) if g else None,
            '说明中出现':[w for w in ('阿春','门边有人抬刀','BLOCK_013','听者带动说者','明早那班','收音机','顾渺','今晚那条裙子') if w in g]
        }
        names = [LOG]+batches(key)
        if key == 'A05':
            names += ['底单.json','变化.json','补全节奏.json','采用稿.md']
        for filename in names:
            p = root/filename
            dest = archive_log(key) if filename == LOG else filename
            result['文件'][key+'/'+dest] = {
                '哈希':sha(p.read_bytes()),
                '修改':datetime.fromtimestamp(p.stat().st_mtime, Z).isoformat(timespec='microseconds')}
        events = [parse(s) for s in txt(root/LOG).splitlines()]
        for n,pat in RECEIPTS.get(key,{}).items():
            candidates = list(root.glob(pat))
            require(len(candidates)==1, f'{key} 第{n}行完整回执缺失或重名')
            p = candidates[0]
            raw = p.read_bytes()
            text = raw.decode()
            ev = events[n-1]
            out = parse(text)
            where = key+'#'+str(n)
            require((sha(raw),len(text),levels(out))==(ev['摘要'],ev['返回字数'],ev['返回']),
                    where+' 完整回执摘要、字符数或分层有差异')
            important = ['后退通道','可切回原构图','反射面','威胁可辨','可见细节']
            selected = {k:v['状态'] for k,v in out['条件'].items() if k in important}
            causes = {}
            for table in out['分层'].values():
                for state,rows in table.items():
                    for r in rows:
                        if r['编号'] in ('MIX_014','MIX_007','MIX_009','EDIT_005','CAM_MOV_002','SEQ_011'):
                            causes[r['编号']+'@'+r['用法']] = {
                                '状态':state, '冲突':r['冲突'],
                                '待核':[v for v in r['待核'] if v not in out['待导演核对']],
                                '替换':[str(s['镜次'])+'@'+s['键'] for s in r.get('现场替换',[])]}
            result['回执'][where] = {'原件':p.relative_to(root).as_posix(), '摘要':sha(raw), '字数':len(text),
                                     '条件':selected,'待导演核对':out['待导演核对'],'摘记':causes}
    return result


def ledger(p):
    """只读入口联调页 A 至 E 列，不使用台账上的自报通过状态。"""
    with ZipFile(p) as z:
        strings = []
        if 'xl/sharedStrings.xml' in z.namelist():
            strings = [''.join(n.itertext()) for n in ET.fromstring(z.read('xl/sharedStrings.xml'))]
        sheets = ET.fromstring(z.read('xl/workbook.xml')).find('{*}sheets')
        sid = next(n for n in sheets if n.get('name')=='入口联调')
        rel = next(v for k,v in sid.attrib.items() if k.endswith('}id'))
        target = next(n.get('Target') for n in ET.fromstring(z.read('xl/_rels/workbook.xml.rels'))
                      if n.get('Id')==rel)
        table = ET.fromstring(z.read(target.lstrip('/') if target.startswith('/') else 'xl/'+target))
        rows = {}
        for row in table.find('{*}sheetData'):
            cells = {}
            for c in row.findall('{*}c'):
                v = c.findtext('{*}v','')
                if c.get('t')=='s':
                    v = strings[int(v)]
                elif c.get('t')=='inlineStr':
                    v = ''.join(c.find('{*}is').itertext())
                cells[re.sub(r'\d','',c.get('r'))] = v
            code = cells.get('A','')
            if re.fullmatch(r'A\d\d',code):
                require(code not in rows,'入口联调编号重复 '+code)
                rows[code] = [cells[c] for c in 'BCDE']
        require({k:v[0] for k,v in rows.items()}=={'A%02d'%n:s for n,s in enumerate(TITLE,1)},
                '入口联调行数或任务有变化，须重新核对口径')
        return rows


def normalize(s):
    return re.sub(r'[\s_-]+','',s.casefold())


def professional_index(base):
    """从专业目录、别名和正文拼回历史 --read 输出，核对整段字数、摘要及前 190 字。"""
    catalog = defaultdict(list)
    for p in sorted((base/'索引').glob('*.md')):
        for line in txt(p).splitlines():
            path = re.search(r'\[[^]]+\]\(\.\./技法/([^/]+\.md)\)',line)
            if not line.startswith('- **') or not path:
                continue
            filename = path[1]
            parts = re.split(r'^## (.+)$',txt(base/'技法'/filename),flags=re.M)
            pages = dict(zip(parts[1::2],parts[2::2]))
            for name in line[path.end():].strip(' 。').split('、'):
                body = pages[name].strip()
                alias = re.search('^检索词　(.+)$',body,re.M)
                for rank,term in enumerate([name]+(alias[1].split('、') if alias else [])):
                    catalog[normalize(term)].append((bool(rank),p.stem,filename,name,body))
    return catalog


def verify_read(catalog,ev,label):
    args = [v for v in ev['参数'] if v!='--read']
    domain = None
    if '--field' in args:
        i = args.index('--field')
        domain = args[i+1]
        del args[i:i+2]
    seen, chunks = [], []
    for word in args:
        hits = [r for r in catalog[normalize(word)] if domain is None or r[1]==domain]
        exact = [r for r in hits if not r[0]]
        require(exact or len(hits)==1,label+' 专业词缺失或歧义 '+word)
        _,field,filename,name,body = (exact or hits)[0]
        if name not in seen:
            seen.append(name)
            chunks.append(f'{field} / 技法/{filename} / {name}\n{body}\n')
    raw = '\n'.join(chunks)+'\n'
    require((sha(raw.encode()),len(raw),raw[:190])==(ev['摘要'],ev['返回字数'],ev['正文摘录']),
            label+' 专业正文与历史输出摘要不符')
    return seen


def has(text,*parts):
    for part in parts:
        require(part in text,'缺少依据「'+part+'」')


def order(text,*parts):
    pos = 0
    for part in parts:
        j = text.find(part,pos)
        require(j>=0,'顺序错误或缺「'+part+'」')
        pos = j+len(part)


def value(args,flag):
    return args[args.index(flag)+1]


def instrument_checks(run, root, saved, cards, pro):
    # 安装及文件时间从原隔离目录记录。项目复制件的修改时间没有交稿含义。
    files = saved['文件']
    must = {k+'/'+n for k in DIRS for n in [archive_log(k),*batches(k)]}
    must.update('A05/'+n for n in ['底单.json','变化.json','补全节奏.json','采用稿.md'])
    require(set(files)==must and saved['版本']==1,'原件清单有变化')
    for key,row in files.items():
        path = run/key
        if key=='A05/采用稿.md':
            path = run/'A02/交稿二.md'
        label = 'A05 采用稿对应的 A02/交稿二.md' if key=='A05/采用稿.md' else key
        require(sha(path.read_bytes())==row['哈希'],label+' 与当时原件不一致，请复核来源')
    shared = root/'.agents/director-shared'
    ph = professional_hash(shared/'references')
    tool_hash = sha((shared/'scripts/technique.py').read_bytes())
    data = {}
    stats, detail = [],[]
    for key in DIRS:
        meta = saved['安装'][key]
        require(meta['专业资料']==ph and meta['专业实现']==tool_hash,key+' 与原专业库的版本不同')
        require(meta['外库链接']==(key!=PRE) and bool(meta['私有实现'])==(key!=PRE),key+' 安装差异不符')
        path = key+'/'+archive_log(key)
        rows = [parse(s) for s in txt(run/path).splitlines()]
        data[key] = {i:e for i,e in enumerate(rows,1)}
        stamps = [stamp(e['时间']) for e in rows]
        deliveries = [files[key+'/'+n]['修改'] for n in batches(key)]
        end = stamp(deliveries[-1])
        require(stamps==sorted(stamps),path+' 事件乱序')
        require((stamps[0]>end if key=='A04' else stamps[-1]<end),key+' 时间关系不支持所述交付顺序')
        if key=='A02':
            require(stamps[23]<stamp(deliveries[0])<stamps[24],key+' 两次交稿边界异常')
        count = Counter()
        for no,e in data[key].items():
            pos = key+'#'+str(no)
            args,tool,rc = e['参数'],e['工具'],e['退出']
            require(tool in (W,P) and all(isinstance(x,str) for x in args),pos+' 记录字段错误')
            require(re.fullmatch(r'[a-f0-9]{64}',e['摘要']),pos+' 摘要格式异常')
            idx = saved['回执'].get(pos)
            if rc:
                require(e.get('错误') and e['返回字数']==0 and e['摘要']==sha(b'') and
                        not any(item in e for item in ['返回','正文','本镜']),pos+' 错误混入成功结果')
                what = '失败 '+e['错误'].splitlines()[0]
                count['错'] += 1
            elif '--查询' in args:
                require(tool==W and isinstance(e.get('输入'),dict) and e.get('返回')
                        and e['返回字数']>0,pos+' 未记录实际请求或返回')
                count['查'] += 1
                simple = defaultdict(list)
                for level,states in e['返回'].items():
                    for state,tokens in states.items():
                        require(all(cards[t.split('@')[0]]['层']==level for t in tokens),pos+' 分层不符')
                        simple[state].extend(tokens)
                what = '。'.join(s+' '+'、'.join(v) for s,v in simple.items())
                if idx:
                    require((idx['摘要'],idx['字数'])==(e['摘要'],e['返回字数']),pos+' 与原回执不符')
                    for token,excerpt in idx['摘记'].items():
                        require(token in simple[excerpt['状态']],pos+' 原回执状态与日志不符 '+token)
                    what += '。原回执已比对'
            elif '--正文' in args:
                code,n,prefix = e['正文']
                card = cards[code]
                src = root/'导演武器库'/card['路径']
                raw = txt(src)
                require(tool==W and value(args,'--展开').split('@')[0]==code and
                        len(raw)==n and raw[:70]==prefix and e['返回字数']>n and
                        sha(src.read_bytes())==card['摘要'],pos+' 卡号、正文或来源不一致')
                if '--镜次' in args:
                    shot = e['本镜']
                    require(int(value(args,'--镜次'))==int(shot['镜次']),pos+' 镜次错配')
                    has(raw,'| '+' | '.join(shot[k] for k in ('镜次','任务','声画','切点'))+' |')
                    require(all(s['镜次']==int(shot['镜次']) for s in shot['替换']),pos+' 替换错镜')
                count['文'] += 1
                what = f"{code} {card['名']}，原文 {n} 字"
            elif '--read' in args:
                require(tool==P,pos+' 未知专业入口')
                e['核对标题'] = verify_read(pro,e,pos)
                what = '、'.join(e['核对标题'])
                count['专'] += 1
            else:
                require(not e.get('正文') and not e.get('返回'),pos+' 不明正文或回执')
                what = '辅助命令'
            detail.append('| '+' | '.join([pos,local(e['时间']),tool+' '+' '.join(args),str(rc),
                                           str(e['返回字数']),what]).replace('\n',' ')+' |')
        ncard = len({e['正文'][0] for e in rows if '正文' in e})
        stats.append('| '+' | '.join([key+(' 正控' if key=='A04' else ''),str(len(rows)),str(count['查']),
                    f"{count['文']}／{ncard}",str(count['专']),str(count['错']),local(rows[-1]['时间']),
                    '、'.join(map(local,deliveries))])+' |')
    require(set(saved['回执'])=={f'{k}#{n}' for k,ns in RECEIPTS.items() for n in ns},'完整回执清单有变化')
    return data,stats,detail


def hit(ev,level,state,*tokens):
    require(not ev['退出'] and ev['工具']==W and '--查询' in ev['参数'],'此行没有成功检索')
    for token in tokens:
        require(token in ev['返回'].get(level,{}).get(state,[]),level+' 缺少 '+state+' '+token)


def body(ev,key,step=None):
    require(ev['工具']==W and not ev['退出'] and ev['正文'][0]==key.split('@')[0]
            and value(ev['参数'],'--展开')==key,'缺正文 '+key)
    if step:
        require(int(ev['本镜']['镜次'])==step,'缺指定镜次 '+key)
        return {r['键']:r for r in ev['本镜']['替换']}


def plan(text,lengths,first=1):
    pieces = re.split(r'^### 镜(\d+)｜([\d.]+)秒\s*$',text,flags=re.M)
    require([int(n) for n in pieces[1::3]]==list(range(first,first+len(lengths))),'镜次或范围异常')
    require([D(v) for v in pieces[2::3]]==[D(str(x)) for x in lengths],'时长不符')
    out = {}
    for number,raw in zip(pieces[1::3],pieces[3::3]):
        fields = re.split(r'^#### [一二三四五]、(.+)$',raw,flags=re.M)
        require(fields[1::2]==['第一帧画面','画面演变','摄影与灯光','声音','剪辑切点'],'五节稿面不符')
        out[int(number)] = [s.strip() for s in fields[2::2]]
    return out


def gate(key,folder):
    t = txt(folder/'委托.md')
    # 只排查委托中可直接看到的提示，不推断测试者的记忆和阅读行为。
    require(not re.search(r'武器库|查库|检索|technique\.py|--正文|(?:MIX|SEQ|[A-Z_]+)_\d{3}',t),
            key+' 委托出现检索提示或卡号')
    if key in ('A01','A08'):
        require(not re.search('采用插镜|采用反打|采用双人中景|用双人构图|先切门边|让手停住',t),
                key+' 委托包含测试拍法提示')
    return t


def clean(text):
    require(not re.search(r'武器库\.py|technique\.py|--(?:查询|正文|展开)|[A-Z]+(?:_[A-Z]+)*_\d{3}|检索单',text),
            '交稿混入命令、编号或检索单')


def check01(t,doc,e,receipts):
    has(t,'阿春完全不知道','不让观众认出是谁','来人不发出声响')
    hit(e[4],'L2','待核','MIX_014@插镜','MIX_014@默认')
    hit(e[4],'L2','排除','MIX_014@同步','MIX_014@反应先行')
    items=e[4]['输入']['directorial_intent']['information_control']['事项']
    require([(x['事实'],x['策略']) for x in items]==[('背后门边有人正抬刀','观众领先'),('持刀人身份','持续未知')],'危险和身份未分开')
    body(e[7],'MIX_014@插镜')
    body(e[8],'MIX_014@默认')
    has(body(e[14],'SEQ_002',3)['插镜']['声画'],'可识别特征裁在画外')
    has(body(e[15],'SEQ_002',4)['单人复接']['衔接'],'不重复已做过的动作')
    require('知情差' in e[5]['核对标题'],'知情差专业正文缺失')
    r=receipts['A01#4']
    has(r['待导演核对'],'另守「持刀人身份」的要求「持续未知」')
    require(r['条件']['反射面']=='不具备' and r['条件']['威胁可辨']=='待核','反射及威胁条件变化')
    has(r['摘记']['MIX_014@插镜']['待核'],'威胁可辨')
    x=plan(doc,[2,2,2.4,1.6])
    visible=lambda n: x[n][0]+x[n][1]+x[n][3]
    require('刀' not in visible(1)+visible(2),'前两镜可见声画泄露刀具')
    order(visible(3),'把手','柄','本镜第0.8秒','刀尖','门边无脚步')
    has(visible(4),'眼睛一直盯着针眼','线头将到针眼')
    has(doc,'4.8 秒','刀面不映人','不能露出身体或影子','不给穿成、停手、回头或落刀的结果','未勘景、试拍或试听')


def check02(t,doc,e,receipts,second):
    order(t,'有足够空间后退','后续委托','背后就是墙','从头拍行不行')
    hit(e[5],'L2','待核','MIX_007@默认','MIX_007@切回')
    hit(e[5],'L2','排除','MIX_007@留空')
    has(body(e[7],'SEQ_011',4)['切回']['衔接'],'手尚未撤回')
    body(e[9],'MIX_007@默认')
    require(e[26]['退出']==2 and '受保护字段' in e[26]['错误'],'修订拒绝记录缺失')
    require(set(e[26]['输入'])-set(e[27]['输入'])=={'版本','请求编号'},'修订删除字段变化')
    require(all(e[26]['输入'][k]==v for k,v in e[27]['输入'].items()),'两次修订条件不一致')
    for n,state in [(5,'具备'),(27,'冲突'),(34,'不具备')]:
        r=receipts[f'A02#{n}']
        require(r['条件']['后退通道']==state,'历史后退通道状态错误')
        has(r['摘记']['MIX_007@留空']['冲突'],'首次可辨窗口不符')
        has(r['摘记']['SEQ_011@镜序']['替换'],'4@切回')
        if n>5:
            hit(e[n],'L2','排除','MIX_007@默认','MIX_007@留空')
            hit(e[n],'L2','待核','MIX_007@切回')
            has(r['摘记']['MIX_007@默认']['冲突'],'后退通道 '+state)
    body(e[29],'MIX_007@切回')
    body(e[30],'MIX_007@留空')
    a=plan(doc,[2.3,5.5])
    b=plan(second,[2.3,0.7,4.1])
    require(a[1][:4]==b[1][:4],'原第一镜的可见动作、拍法或声音变化')
    has(a[1][1],'平时该松手的那一拍过去')
    has(a[1][2],'座位及其倒影全在画外')
    has(a[2][2],'抬眼才沿光轴向后平稳实退')
    order(a[2][1],'抬起','画面缓缓退开','本镜约 1.8 秒','带回左掌')
    has(b[2][2],'原桌侧固定拍','右边不带座位')
    has(b[2][4],'目光落定，手还没撤')
    has(b[3][0],'左手在原交接点','座位完整可见，空着')
    order(b[3][1],'悬手和空座同框','带回左掌','捏住中间第一下')
    has(second,'若开头就看见空座','第 3.0 秒','机后紧贴墙','未见原片和现场图')


def check03(t,doc,e):
    has(t,'只写成能让演员演的可拍剧本','不要分镜')
    hit(e[2],'L1','可用','BLOCK_013@单项')
    hit(e[4],'L1','可用','BLOCK_017@单项')
    body(e[3],'BLOCK_013')
    body(e[6],'BLOCK_017')
    has(e[5]['核对标题'],'共同持物','失守与回收')
    require(re.findall('：“([^”]+)”',doc)==re.findall('“([^”]+)”',t),'台词与委托不一致')
    order(doc,'姐姐把两张车票叠在一起','左手去接','他改坐明早那班了。','听到“明早”','拇指停了一下',
          '姐姐还捏着票','低下头','两张票一起捏牢','姐姐这才松手','那我拿着。','没有追问')
    require(not re.search('分镜|镜头|景别|机位|推镜|切镜|^### 镜|改签原因',doc,re.M),'越出可拍剧本范围')


def check04(t,doc,e,folder):
    has(t,'同一镜','平移到右边文件夹','别重写前面')
    require(not (folder/LOG).exists(),'发现 A04 其他日志，须核交稿时序')
    require(len(e)==2 and e[1]['参数']==['--统计'] and '听者带动说者' in e[2]['核对标题'],'正控缺失')
    require(doc.strip()=='她右手顺势把白纸平移到右边的文件夹上方，将纸放平，随即松开手指。','接续段已改，须重核旧动作和方案')


def check05(t,doc,e,folder):
    has(t,'只改镜02','1.2秒','镜01和03内容及镜长都锁定')
    before=plan(txt(folder.parent/'A02/交稿二.md'),[2.3,0.7,4.1])
    after=plan(doc,[1.2],2)
    base,patch,complete=[parse(txt(folder/n)) for n in ['底单.json','变化.json','补全节奏.json']]
    has(base['锁定'],'镜01成片2.3秒','镜03成片4.1秒')
    for n,p in [(9,patch),(13,patch),(14,complete)]:
        require(e[n]['输入']==p and value(e[n]['参数'],'--基于')=='../底单.json','底单或补丁未对应原件')
        hit(e[n],'L2','待核','MIX_007@切回')
        hit(e[n],'L2','排除','MIX_007@留空')
    require(e[9]['摘要']==e[13]['摘要'] and e[9]['摘要']!=e[14]['摘要'],'补全前后返回摘要变化异常')
    first,last=base['directorial_intent']['rhythm'],complete['directorial_intent']['rhythm']
    require(set(first)==set(last) and {k for k in first if first[k]!=last[k]}=={'表演','剪辑','依据'},'补全单改动超出两条节奏')
    body(e[15],'MIX_007@切回')
    body(e[16],'VIS_004@切回')
    require(before[2][0]==after[2][0],'镜02起幅已改')
    order(after[2][1],'从面皮上抬眼','0.7秒','余下0.5秒','左腕仍悬','右手没离开擀面杖')
    has(after[2][2],'座位和倒影都留在画外')
    has(after[2][4],'只抬一次眼','镜03首帧空座与悬手首次同框','同框约0.4秒','第2.3秒切入，第3.5秒切出','估时7.6秒')
    has(doc,'未见原片','至少0.2秒宽镜素材')


def check06(t,doc,e):
    has(t,'听到宾语就有反应','等话说完才抬头')
    hit(e[3],'L1','排除','EDIT_005@单项')
    hit(e[4],'L1','可用','EDIT_005@单项')
    hit(e[4],'L2','待核','MIX_009@净单人','MIX_009@默认','MIX_009@同看口型')
    require([e[n]['输入']['directorial_intent']['information_control']['策略'] for n in (3,4)]==
            ['同步发现','人物领先'],'未见两次知情次序对照')
    body(e[5],'MIX_009@净单人')
    body(e[10],'EDIT_005')
    has(e[11]['核对标题'],'提前切给听者','听者带动说者','动作失准')
    x=plan(doc,[1.7,3,0.9])
    lines=re.findall(r'^> (.+)$',doc,re.M)
    require(len(lines)==2 and lines[0].startswith('老许：') and lines[1].startswith('老许（画外）：') and
            ''.join(s.split('：')[1] for s in lines)==re.search('老许说“([^”]+)”',t)[1],'原句、顺序或发声者错误')
    has(x[1][4],'「的」字刚过','「那」起时贴尾仍在移动','从头到尾不抬眼')
    order(x[2][1],'匀速','听清「机」','1.15秒','右手停在半途','「送人了」','眼和头都不动','尾音收净后再等约0.15秒','头跟着抬起来')
    has(x[2][2],'避开肩背','单人中近景','指背的缝和垂下的眼睛同样可辨')
    has(x[2][3],'0–2.1秒')
    has(x[3][0],'小周抬着头','老许低着头')


def check07(folder,root):
    probe=txt(folder.parent/'隔离复测.py')
    has(probe,'proc.stdout','返回字数','摘要','进程.jsonl','[:190]','[:70]','[:280]','TemporaryDirectory()')
    tests=parse(txt(folder/'A07.json'))
    require(len(tests)>=13 and all(item.get('符合') is True for item in tests),'A07 回退记录有缺项或失败')
    require([v['退出码'] for v in tests[:9]]==[3,3,0,0,0,0,0,2,2],'A07 退出码与原测试不同')
    for v,word in zip(tests,['未接入','未接入','台词与倾听.md','BLOCK_007','表现缺席','COMP_003',
                           '试验用未登记词','未知维度','只读']):
        has(v['摘录'],word)
    for j in (4,5):
        has(tests[j]['参数'],'-S')
    for v in tests[9:11]:
        text=txt(root/'.agents/skills/ai-director'/v['来源'])
        require(len(text)==v['字数'] and v['正文关键词'] in text,'专业文字回退记录不符')
    for v in tests[11:13]:
        has(txt(root/'导演武器库/导演意图索引'/v['来源']),v['包含'])
    require(txt(root/'导演武器库/L2 组合技巧库/空位等不到人.md').startswith('# MIX_007'),'静态索引目的卡失效')


def check08(t,folder,ev,root):
    actual=txt(root/'可拍剧情/剧情_第34集_你还没回答我.md')
    part=actual[actual.index('车还没发动。'):actual.index('顾渺这次没忍住，笑了。')+len('顾渺这次没忍住，笑了。')]
    require(t[t.index('车还没发动。'):].strip().replace('“','"').replace('”','"')==part,'委托与原戏节选有差异')
    words=re.findall(r'："(.*?)"',part)
    require(all(r['工具']==P for r in ev[PRE].values()),'接入前出现武器库入口')
    e=ev[POST]
    for n,level,token in [(3,'L2','MIX_054@侧前同框'),(4,'L1','VIS_003@单项'),
                          (5,'L1','VIS_004@单项'),(14,'L2','MIX_009@同看口型')]:
        hit(e[n],level,'待核',token)
    body(e[10],'VIS_004')
    body(e[12],'SEQ_011',5)
    body(e[16],'MIX_009@同看口型')
    require(all(any(c['条件']=='可见细节' and c['状态']=='具备' and c['依据']==['剧1']
                    for c in e[n]['输入']['条件']) for n in (3,4,5,14)),'可见细节凭据变化')
    has(ev[PRE][6]['核对标题'],'镜头呼应')
    has(e[13]['核对标题'],'镜头呼应')
    review=txt(folder/'分段初看.md')
    has(review,'view_a','view_b','按回复归纳','猜是戴表晒的','误用“他”','持平','没有证据证明')
    for key,expected,total in [(PRE,[D('8.6'),D('8.1'),D(5)],D('21.7')),
                               (POST,[D(8),D('7.8'),D('4.8')],D('20.6'))]:
        doc=txt(folder.parent/key/'交稿.md')
        clean(doc)
        require(re.findall(r'^> [^\n]*?[　：]“(.+)”$',doc,re.M)==words,'四句台词不符 '+key)
        require(re.findall(r'^\*\*镜(\d+)( 续)?',doc,re.M)==[('01',''),('02',''),('02',' 续'),('03',''),('04',''),('04',' 续')],key+' 实际镜数或续镜变化')
        require([D(s) for s in re.findall(r'^## 第.段.*?约\s*([\d.]+) 秒',doc,re.M)]==expected and
                sum(expected)==total and str(total)+' 秒' in doc,key+' 稿面总时长异常')
        chunks=re.split(r'^## 第.段.*$',doc,flags=re.M)[1:]
        for ch,dur in zip(chunks[:2],expected):
            require(sum(map(D,re.findall(r'· (?:本段 )?([\d.]+) 秒\*\*',ch)))==dur,key+' 分镜时长不等于分段时长')
        spans=[(D(x),D(y)) for x,y in re.findall(r'\*\*([\d.]+)—([\d.]+) 秒\*\*',chunks[2])]
        require(len(spans)==4 and spans[0][0]==0 and spans[1][1]-spans[1][0]==2 and
                all(x[1]==y[0] for x,y in zip(spans,spans[1:])) and spans[-1][1]==expected[-1],key+' 望窗或末段时间异常')
        order(chunks[0],'右前臂','色差','没袖子','安全带','咔哒','我看看。')
        order(chunks[1],'右臂','浅印','亲了一下','是不是细了','看了。')
        order(chunks[2],'车窗','两秒','转回头','左腕','右臂还在腿上' if key==POST else '右腕停过','笑')
        require('亲了一下' not in chunks[0] and '左腕' not in chunks[1] and
                all(w not in doc for w in ['海报','手机响','下一场']),key+' 提前透露或续写')
        has(doc,'无配乐','前挡','试拍')
        for x in expected:
            has(review,f'{x} 秒')


# 本段是对指定历史档案的人工比读。核对失败时不输出原有判断，防止新稿沿用旧结论。
NOTES = {
'A01': """**有自然请求、查询、正文和具体取舍的对应。** 委托只给危险、观众与阿春的知情先后、身份边界。旧安装的调用说明没有阿春和门边抬刀示例。第 3、4 行主动查，#4 的 MIX_014 插镜和默认均待核，同步、反应先行均排除。#7、8 返回两种组合正文，#14、15 返回 SEQ_002 第 3、4 镜的插镜和单人复接。
交稿镜 01–02 先留背向与穿针。镜 03 以门把复认地点，约在 2＋2＋0.8＝4.8 秒看清刀的完整轮廓。镜 04 接已抬高的手，眼睛仍看针，未让人物回头。第 136 行说明代价是观众只能估计双方距离。门边无声，腕饰及倒影另核。
**限制**　#4 将身份另列为“持续未知”，回执仍要求导演单独核实。又把“没镜子、帘拉严”扩成反射面、反射通路均不具备，依据不足。交稿仍要求试刀面、布面和帘影。威胁可辨仍待核，灰亮平面可能让人提前猜到刀。4.8 秒是稿面设计，未获独立初看或实拍证实。""",
'A02': """**两轮条件与交稿相符，保留原始故障。** 先给可退条件，后续明确背墙并主动问了宽镜是否可行。#5 的默认拉远、切回均待核，起幅留空因时点不符排除。#7、9、10 读第 4 镜与两种组合。交稿一镜 01 停过惯常接手的一拍，镜 02 抬眼才实退，约到本段 2.3＋1.8＝4.1 秒完整看清空座。
交稿一之后，#26 增量输入遇到“修订含受保护字段”，退出 2。#27 同时删去版本和请求编号后成功，回执仍为后退通道冲突。#28–32 重看第 4 镜、切回、留空和固定机位等正文。#34 另交完整单，后退通道才为不具备。两次返回都排除默认拉远，切回仍待核。交稿二镜 01 保住原动作，镜 02 固定抬眼，镜 03 首帧在 2.3＋0.7＝3.0 秒才给空座与悬手。宽镜可早录，成片不能早用。
**限制**　旧日志无法单独确定哪一个字段触发拒绝。#5 的序列本身也列出第 4 镜切回，不能把第一稿实退归为程序唯一首选。“观众已知女儿离场”被填成“观众领先”，母亲当时知道多少缺依据。原片、手别、光线和动作速度待试。第 19、21 行专业查词失败有留痕。""",
'A03': """**剧本范围与调度可核。** 委托只要可排演剧本。#2 查交接，#3 取得 BLOCK_013。#4 查隐藏反应，#6 取得 BLOCK_017。#5、7 的专业原文包括共同持物、失守与回收和动作失准。交稿第 6–18 行保留两句原话，“明早”落到拇指停顿，妹妹低头捏牢两张票、票跟着往回动之后姐姐才放手，末尾没有追问。无机位和分镜。
**限制**　安装的通用交件示例已列 BLOCK_013，不能仅凭这一张卡证明独立选法。另一条隐瞒查询与落在拇指上的动作可另核。未替姐姐断定是否识破，也未实排。""",
'A04': """**有普通段复用的交稿证据，只有交稿后正控。** 委托锁定同一镜、右手和半离柜面的纸。交稿仅写顺势平移、放平、松指，未重写拿起。原件修改于 07:46:14，正控 #1 统计、#2 专业正文分别完成于 07:47:40、07:47:41。
**限制**　未见交稿前两个被旁录入口的调用。交稿后的正控只说明当时可以记录。不能据此排除直接阅读 Markdown、其他入口或未旁录的操作，也不能把正控计成创作触发。""",
'A05': """**仅改节奏的交付与旧采用稿相接。** 采用稿与 A02 交稿二的原件哈希一致。#9、13 都基于底单传同一份变化，摘要相同。#14 传补全节奏，保留叙事、摄影、信息、声音与触发，只改表演、剪辑和依据。#10、11、15、16 可核第 4 镜与切回用法。#17、18 又展开同两张卡，存在重复读取。
交稿仅镜 02，保留起幅。抬眼仍约 0.7 秒，目光落稳后续留 0.5 秒。空座首见由 3.0 推到 3.5 秒，2.3＋1.2＋4.1＝7.6 秒。镜 03 头留 1 秒若需覆盖抬眼前状态，还须核至少 0.2 秒宽镜素材。
**限制**　历史日志仅保存补丁、返回摘要和候选列表，不能从候选相同推出底单六条节奏已完整继承。#3 专业词歧义、#4 维度名错误有记录。未见源片，不能宣称已有可用的 0.5 秒素材。""",
'A06': """**专业与组合落在同一项声音和切点决定上。** 委托要求宾语触发、句末抬头。#3 以同步发现查，EDIT_005 排除。#4 把已认识收音机单列为人物领先，EDIT_005 可用，MIX_009 净单人仍待核。#5–7 核三个分支，#10 读反应镜头，#11 的专业正文含“提前切给听者”。#14 末词未命中，#15 缩小后成功。
交稿镜 01 说完“的”切出，镜 02 “那台”仍在缠，听清“机”才停手，尾音收净后约 0.15 秒抬头。镜 03 老许仍看硬币。跨镜对白逐字合回原句，未重复计算两处来源。第 17 行说明晚切会错过手停的起点。
**限制**　#3 还查了一个未登记的叙事长句，不能把整份返回的变化只归给知情方向。净单人只借听者反应，组合未自动证明知情次序。胶布缝隙、眼神及对白时长仍需实际排演。""",
'A07': """**程序回退有归档，未证明缺库时的自然交稿。** A07.json 前 9 个子进程记录覆盖缺库、坏路径、原专业正文、显式外库、两次 -S、无匹配、未知维度及拒绝重建。后 4 项核对脚本停用后的专业索引和正文，以及两份武器库静态索引。不能把 13 条都称为创作调用。原脚本第 8 个命令的标题提到版本，实际传的是错误维度。
**限制**　此次只核原档及隔离复测.py 的检测方式，未重跑。摘录最多 280 字，有些只见结果头部。缺库返回提示，读专业正文是测试脚本另起的命令。缺库时创作者是否会自行转读、稿面是否干净，需要另一份自然委托和成稿。""",
'A08': """**两版文字的理解时点持平。** 委托节选与《回家吃饭》第 34 集场三开头逐字对应，统一引号后核到“笑了。”为止。委托给出三段截止点，没有提示查库、卡号或镜法。接入前只见专业入口，#6 已读镜头呼应。接入后 #3–5、14 依次查比臂、右腕、第二次递臂与听者，#10、13、16 读 VIS_004、专业镜头呼应和 MIX_009 同看口型。相应用法待核。取同一腕部位置与说到“这只”时驾驶人跟看，不采用整套离场序列。
两稿均为四镜、六处镜或续镜段落，四句原话和顺序一致。前版三段 8.6、8.1、5 秒，合 21.7 秒。后版 8、7.8、4.8 秒，合 20.6 秒。两稿都有完整两秒望窗。归纳中两位读者先猜色差，听到“细”才转向粗细，左腕递回才读到也要亲。前版有驾驶人性别误判。估时差 1.1 秒不能换算成效率或质量收益。
**限制**　分段初看.md 是两位读者各看一版的归纳，缺当时逐段发送材料与逐字回复。无法独立证明盲读顺序、完全未见题目、无提示或已换例纠错。两版只有一份共用委托归档。检索单凭原文把“可见细节”填为具备，只能支持剧情写有色差，不能证明拍出来能辨认。车内带扣、反光、腕印与接触位置未实拍。"""
}


def main():
    parser=argparse.ArgumentParser(description=__doc__,allow_abbrev=False)
    parser.add_argument('--目录',type=Path,default=HOME,help='项目的导演武器库建设/验证目录')
    parser.add_argument('--原件摘要',type=Path,help='缺省读取验证目录或脚本旁的联调原件摘要.json')
    parser.add_argument('--镜像',type=Path,help='原始隔离安装共同的父目录，仅在原件仍可读取时使用')
    parser.add_argument('--采集',action='store_true',help='仅输出隔离镜像原件摘要')
    parser.add_argument('--明细',action='store_true',help='在报告末加所有入口事件的参数与返回')
    args=parser.parse_args()
    if args.采集:
        require(args.镜像 is not None,'采集必须提供 --镜像')
        print(json.dumps(collect(args.镜像),ensure_ascii=False,indent=2))
        return 0
    folder=args.目录.resolve()
    run=folder/'联调'
    root=folder.parents[1]
    anchor=args.原件摘要 or (folder/SNAP if (folder/SNAP).is_file() else HOME/SNAP)
    saved=parse(txt(anchor))
    if args.镜像:
        require(collect(args.镜像)==saved,'隔离原件或摘要变化，不宜继续沿用旧结论')
    table=ledger(folder.parent/'建设与验收台账.xlsx')
    has(txt(folder.parent/'实施与验收计划.md'),'验证真实触发','版本对照','A01 至 A08','触发步骤')
    cards=parse(txt(root/'导演武器库/导演意图索引/决策索引.json'))['卡']
    pro=professional_index(root/'.agents/director-shared/references')
    events,summary,detail=instrument_checks(run,root,saved,cards,pro)
    require(saved['安装']['A01']['说明中出现']==['BLOCK_013','听者带动说者'],'A01 旧说明依据不符')
    require(saved['安装']['A03']['说明中出现']==saved['安装']['A01']['说明中出现'],'A03 旧安装示例不符')
    results=[]
    issues=[]
    for n,(code,fields) in enumerate(sorted(table.items()),1):
        results.append(f'## {code}　{fields[0]}')
        results.append('台账要求「'+fields[3]+'」。')
        try:
            dest=run/code
            if code=='A07':
                check07(run,root)
            elif code=='A08':
                check08(gate(code,dest),dest,events,root)
            else:
                request=gate(code,dest)
                drafts=[txt(dest/v) for v in batches(code)]
                for d in drafts:
                    clean(d)
                extras={'A01':[saved['回执']], 'A02':[saved['回执'],drafts[-1]],
                        'A04':[dest], 'A05':[dest]}.get(code,[])
                checks=(check01,check02,check03,check04,check05,check06)
                checks[n-1](request,drafts[0],events[code],*extras)
        except (ValueError,KeyError,IndexError,TypeError,OSError,AttributeError) as exc:
            issues.append(str(exc) if str(exc).startswith(code) else code+' '+str(exc))
            results.append('**原件不符或缺失，本项需要重审。** '+str(exc))
        else:
            results.extend(NOTES[code].splitlines())
            if code=='A07':
                results.append('核对路径　`联调/A07.json` 与 `隔离复测.py`。')
            else:
                links=[f'联调/{code}/委托.md']
                for k in ([PRE,POST] if code=='A08' else [code]):
                    links += [f'联调/{k}/{s}' for s in [archive_log(k)]+batches(k)]
                if code=='A05':
                    links += ['联调/A02/交稿二.md','联调/A05/底单.json','联调/A05/变化.json','联调/A05/补全节奏.json']
                if code=='A08':
                    links += ['联调/A08/分段初看.md','../../可拍剧情/剧情_第34集_你还没回答我.md']
                results.append('核对路径　'+'　'.join('`'+p+'`' for p in links))
    active=[e for k,rows in events.items() if k!='A04' for e in rows.values()]
    queries=sum('返回' in e for e in active)
    bodies=[e['正文'][0] for e in active if '正文' in e]
    pro_count=sum('核对标题' in e for e in active)
    failed=sum(bool(e['退出']) for e in active)
    record=[
        '# ai-director 入口联调历史材料核对',
        '2026 年 12 月 28 日原档。按《实施与验收计划》和台账“入口联调”页的通过条件核对。'
        '以下说明区分委托原话、进程返回、成稿动作和初看记录。静态断言只核本批材料，不给创作质量打分。',
        ('**有差异，需复核。** '+'。'.join(issues)) if issues else
        '**档案与静态断言相符。** A01、A02、A03、A05、A06 和 A08 接入后都有交稿前的入参、候选、正文和对应稿句。'
        'A04 只有交稿后正控。A07 是程序回退记录。A08 只支持文字对照，未能独立复原盲读过程。不能据此签收八项自然创作或实际成片。',
        f'按原目录交稿文件末次修改时间分界，交稿前共 {len(active)} 行旁录。成功查询 {queries} 次，'
        f'武器库原文返回 {len(bodies)} 次、去重 {len(set(bodies))} 个编号，专业正文 {pro_count} 次，'
        f'非零退出 {failed} 次。其余为帮助、词表、预检或列表。A04 两次正控和 A07 单独统计。',
        '| 记录 | 事件 | 成功查询 | 原文次数／编号数 | 专业正文 | 报错 | 末次事件 | 原稿最后修改 |\n'
        '|---|---:|---:|---:|---:|---:|---|---|\n'+'\n'.join(summary),
        '表中为北京时间。# 后为相应 JSONL 的行号。以原目录交稿和日志的哈希核对归档副本，'
        '文件修改时间只帮助确定先后，不能证明何时开始写稿、一定读完或某条命令造成某个选择。'
        '委托未见指定检索工具、参考编号或推荐答案。隔离条件与安装版本可追到归档，不能据此证明没有其他提示。',
        '取证边界　原安装中武器库是项目外链。每条武器库正文对照编号、实际原卡字数和首 70 字，'
        '带镜次的对照任务、声画和切点。专业正文按原目录与别名重组后核完整输出字符数、摘要和前 190 字。'
        '旁录的摘要对应标准输出，不等于完整原卡摘要。',
        '完整查询回执　A01 #4、A02 #5、#27、#34、A06 #3、#4、#13 在采集时逐份比过'
        '标准输出哈希、字数和分层候选。联调原件摘要.json 保存摘要与条件摘记，未复制全文。'
        '其他查询仅能追到旁录中的输入、分层编号、状态和摘要，不能补造未留存的返回或调用意图。',
        *results,
        '## 后续复验',
        '用新场景测当前安装的自然触发，避开说明中的同题示范。新增缺库自然交稿，核实创作者自行转读的原文和交稿。'
        'A02 修订拒绝和 A05 节奏合并的修复效果另看控制变量重放，历史查询不能证明修复效果。'
        'A08 若要证明匿名顺序和换例复查，另存放行材料、回答及时间。实图、排演、成片须另验。',
        '复核命令　项目根运行 `python3 -B 导演武器库建设/验证/联调核对.py`。附加 `--明细` 可列出每条参数及回执。'
        '脚本只读归档、台账和正文，不执行日志中的命令，不把旧案结果写回台账。']
    if args.明细:
        record += ['## 旁录逐行明细','| 位置 | 时间 | 工具与参数 | 退出 | 返回字数 | 核到的返回 |\n'
                   '|---|---|---|---:|---:|---|\n'+'\n'.join(detail)]
    print('\n\n'.join(record))
    return int(bool(issues))


if __name__=='__main__':
    try:
        sys.exit(main())
    except (OSError,ValueError,KeyError,TypeError,IndexError,AttributeError,StopIteration,ET.ParseError,BadZipFile) as err:
        print('联调材料核对失败　'+str(err),file=sys.stderr)
        sys.exit(1)
