"""关键节拍的检索、原文、取舍与交稿核对。只向指定清单旁写工作记录。"""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from 武器库 import open_session
import 选法

ENTRY = Path(__file__).resolve().with_name('武器库.py')
COMMON = {'依据','条件','必守','禁用','禁止效果','偏好'}
CHOICES = {'采用','舍弃'}


def need(ok, message):
    if not ok:
        raise ValueError(message)


def dump(data):
    return json.dumps(data, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(',', ':'))


def digest(data):
    return sha256(dump(data).encode()).hexdigest()


def pairs(items):
    obj = {}
    for k, v in items:
        need(k not in obj, '重名字段 ' + k)
        obj[k] = v
    return obj


def load(path):
    return json.loads(path.read_text(encoding='utf-8-sig'), object_pairs_hook=pairs)


def fulltext(obj, key):
    value = obj.get(key)
    need(isinstance(value, str) and value.strip() not in ('','略','待填','同上','待定','无'), '缺少具体的' + key)
    return value.strip()


def fields(obj, keys):
    need(isinstance(obj,dict), '应填 JSON 对象')
    extra = set(obj)-set(keys.split())
    need(not extra, '未知字段 ' + '、'.join(sorted(extra)))


def norm(s):
    return re.sub(r'\s+', '', s)


def save(path, obj):
    # 同目录原子替换工具自有的派生记录，旧输入和失败事件另存。
    with tempfile.NamedTemporaryFile(mode='w',encoding='utf8',dir=path.parent,delete=False) as f:
        f.write(json.dumps(obj, ensure_ascii=False, indent=2)+'\n')
    os.replace(f.name, path)


def invoke(args, data=None):
    p = subprocess.run([sys.executable,'-B',str(ENTRY),*args],input=dump(data) if data else '',
                       capture_output=True,text=True,encoding='utf8',timeout=60)
    return p.returncode, p.stdout, p.stderr


def request(scene, beat):
    raw = beat.get('检索单')
    need(isinstance(raw,dict), '未填检索单')
    q = dict(raw)
    need(not {'版本','范围','请求编号','调用方','仅已核实'} & q.keys(), '外层已指定范围与编号，检索须保留待核')
    for name in sorted(COMMON):
        a, b = scene.get('底单',{}).get(name,[]),q.get(name,[])
        need(isinstance(a,list) and isinstance(b,list),name+' 应为数组')
        if a or b or name in q:
            q[name] = a+b
    q.setdefault('依据',[]).append({'编号':'原戏','来源':'剧情事实','内容':beat['原戏']})
    q.update(版本='1.0',调用方='ai-director',请求编号=scene['场']+'-'+beat['编号'],
             范围={'场':scene['场'],'节拍':fulltext(beat,'问题')})
    dims = q.get('directorial_intent')
    need(isinstance(dims,dict) and isinstance(dims.get('intention'),dict),'须填 directorial_intent.intention.主目的')
    fulltext(dims['intention'],'主目的')
    return q


def preflight(info, call):
    errors = list(info['冲突'])
    for x in info['未映射']:
        if x['来源'] in ('显式','事实'):
            errors.append('未映射 '+x['维度']+'='+x['原词']+'，可查 '+str(x.get('其他维度') or '--找词'))
    need(not errors,'；'.join(errors))
    need(info['维度']['intention']['命中词'],'主目的未命中，请先找词')
    if info['维度']['information_control']['命中词']:
        need(info['事实'],'知情策略须绑定具体事实、人物和时点')
    for item in info['事实']:
        for field in ('事实','当事人','时点','策略'):
            fulltext(item,field)
        if len(info['事实']) > 1:
            call(['--查词','信息控制='+item['策略']])
    for x in info['逐镜核查']:
        need(not x['冲突'],'逐镜冲突 '+str(x['冲突']))
    unhandled = [s for s in info['待导演核对'] if '尚未编码的禁用项' in s or '未绑定信息事项' in s]
    need(not unhandled,str(unhandled))


def execute(scene, beat, events, session=None, preview=False):
    """实调公开的私有入口。返回可重放的证据和正文，绝不把专业页记成原卡。"""
    q = request(scene,beat)
    def run(args, raw=None):
        data = session(args,dump(raw) if raw is not None else '') if session else None
        if data is None:
            rc,out,err = invoke(args,raw)
            if rc:
                events.append(dict(参数=args,退出码=rc,错误=(err or out)[:500]))
                return rc, None
            data = json.loads(out) if '--专业' not in args else out.strip()
        event = dict(参数=args,退出码=0)
        events.append(event)
        event['输出摘要'] = digest(data)
        return 0, data

    def call(args,raw=None):
        rc,obj = run(args,raw)
        need(not rc,events[-1].get('错误','调用失败'))
        return obj

    report = dict(检索单=q,候选={},正文={},进程=events)
    rc,info = run(['--预检','-'],q)
    if rc:
        failure=events[-1]['错误']
        # 输入错误、锁定冲突不能通过申报缺库绕过。
        code, _ = run(['--统计'])
        need(code==rc and code in (2,3),failure)
        need(not os.environ.get('AI_DIRECTOR_LIBRARY') or
             not any((p/'导演武器库/README.md').is_file() for p in ENTRY.parents),
             '指定外库异常，请先修复路径或取消环境覆盖')
        report['降级']='缺库' if rc==3 else '入口故障'
    else:
        report['预检']=info
        preflight(info,call)
        result = call(['--查询','-','--精简','--数量','0'],q)
        need(not result.get('冲突'), '查询冲突 '+str(result.get('冲突')))
        found = report['候选']
        enhanced='整场' in scene
        for key,state,level,row in 选法.hits(result):
            candidate=dict(状态=state,**{k:row.get(k) for k in
                ('做法','主目的命中','触发','冲突','待核','代价','得分')})
            if enhanced:
                candidate.update(层=level,方向=选法.direction(level,row),声画=row.get('声画'),
                                 前提=row.get('前提'),手段=row.get('手段',[]))
            found[key]=candidate
        if enhanced and beat['编号']!='整场':
            report['联想']=选法.discover(q,beat,scene['整场'].get('重点',[]),info,call,found)
        if not found:
            report['降级']='无命中'
        else:
            if enhanced:
                grade=beat.get('等级','一般')
                focus=['镜头序列'] if grade=='整场' else scene['整场'].get('重点',[])
                order=选法.select(found,grade,focus)
            else:
                order=sorted(found,key=lambda k: (found[k]['状态']=='排除',not found[k]['主目的命中'],
                           found[k]['状态']=='待核',-(found[k]['得分'] or 0),k))[:2]
            keys=beat.get('精读',order)
            need(isinstance(keys,list) and keys and all(isinstance(k,str) for k in keys)
                 and len(keys)==len(set(keys)), '精读至少一个不同的 编号@用法')
            for key in keys:
                need(key in found, key+' 未在本拍命中。去掉精读先看候选，或在检索单用技巧指定编号')
                if preview:
                    continue
                detail=call(['--展开',key,'--正文','--精简'])
                need(fulltext(detail,'原文') and detail['编号']==key.split('@')[0],'展开原文与用法不符')
                report['正文'][key]={k:detail[k] for k in ('名','原文','选定用法','路径','摘要') if k in detail}
            if preview:
                report['建议精读']=keys
    if '降级' in report and beat['编号']!='整场' and not preview:
        need(beat.get('回退技法'), report['降级']+'，请填写回退技法并重查本拍')
        title=fulltext(beat,'回退技法')
        need(not title.startswith('-'),'回退须给准确技法名')
        body=call(['--专业',title,'--read'])
        need(len(body)>40,'原专业技法没有正文')
        report['专业正文']=body
    return report


def evidence(scene, beat, path, collect, session=None, preview=False):
    if preview:
        return execute(scene,beat,[],session,True)
    q = request(scene,beat)
    inputs=[q,scene['现场'],beat.get('精读'),beat.get('回退技法')]
    if '整场' in scene:
        inputs.extend(['分层检索1',beat.get('等级','一般'),scene['整场'].get('重点',[])])
    signature=digest(inputs)
    folder=path.parent/('.'+path.stem+'-实查')
    proof=folder/(beat['编号']+'-'+signature+'.json')
    if not collect:
        need(proof.is_file(),'缺本拍实查或条件已变，请先运行检索')
    events=[]
    if collect:
        folder.mkdir(exist_ok=True,mode=0o700)
    try:
        result=execute(scene,beat,events,session)
        record={'现场':scene['现场'],'输入摘要':signature,**result}
        if collect:
            save(proof,record)
        else:
            previous=load(proof)
            need(isinstance(previous,dict) and (previous.get('正文') or previous.get('专业正文') or
                 (beat['编号']=='整场' and '降级' in result)), '没有正文，摘要不计')
            need(record==previous,'实查与当前重放不符，须重新检索本拍')
        return result
    finally:
        if collect:
            with (folder/'过程.jsonl').open('a',encoding='utf8') as stream:
                stream.write(dump(dict(编号=beat['编号'],输入摘要=signature,进程=events))+'\n')


def decision(beat, evidence):
    fulltext(beat,'核实')
    entries=beat.get('比较')
    need(isinstance(entries,list) and len(entries)>=2,'至少比较两个方案，可含直拍和被否决的做法')
    if '等级' in beat and beat['等级'] in ('情绪','揭示','高潮'):
        need(len(entries)>=3,'关键拍至少比较三套方案')
        approaches=[norm(fulltext(item,'主要手段')) for item in entries]
        need(len(set(approaches))>=3,'至少三套方案的主要手段须有区别')
    reasons,options,used=set(),set(),[]
    references=evidence['正文']
    for item in entries:
        fields(item,'方案 用法 判断 理由 原文摘录 用法摘录 主要手段')
        label=fulltext(item,'方案')
        reason=fulltext(item,'理由')
        key=fulltext(item,'用法')
        need(norm(label) not in options and norm(reason) not in reasons, '方案或理由重复')
        options.add(norm(label))
        reasons.add(norm(reason))
        need(item.get('判断') in CHOICES,'判断须填采用或舍弃')
        take=item['判断']=='采用'
        if take:
            used.append(label)
        if key=='直拍':
            need(not {'原文摘录','用法摘录'} & item.keys(),'直拍不能冒用卡片')
            continue
        if '降级' in evidence:
            need(key=='专业资料','降级不能代签武器库条目')
            original=evidence['专业正文']
        else:
            need(key in references,key+' 未在本拍展开正文')
            original=references[key]['原文']
            candidate=evidence['候选'][key]
            need(not take or candidate['状态'] in ('可用','替代可用'),key+' 仍为'+candidate['状态']+'，不得当成已核拍法')
            branch=references[key].get('选定用法',{})
            if key.split('@')[-1] not in ('默认','单项','镜序') or '用法摘录' in item:
                snippet=fulltext(item,'用法摘录')
                need(len(norm(snippet))>=4 and any(isinstance(v,str) and snippet in v for v in branch.values()),
                     key+' 用法摘录与本分支不符')
        snippet=fulltext(item,'原文摘录')
        need(len(norm(snippet))>=4 and snippet in original,key+' 须核准确的原文摘录')
    cited={row['用法'] for row in entries}
    if '降级' in evidence:
        fulltext(beat,'降级理由')
        need('专业资料' in cited,'降级要实际对照原专业资料')
    else:
        need(cited.intersection(references),'没有用本拍正文比较')
    need(len(used)==1,'每拍明确选定一个方案')
    return used[0]


def verify_scene(path, source, draft=None, shots=None, collect=False, only=None, expected=None, session=None, preview=False):
    need(path.is_file(),'缺节拍清单 '+str(path))
    scene=load(path)
    fields(scene,'场 现场 底单 节拍 整场')
    enhanced='整场' in scene
    need(not preview or (collect and enhanced),'预览须使用含整场构思的新清单')
    if enhanced:
        plan=scene['整场']
        fields(plan,'构思 检索单 重点 精读')
        fulltext(plan,'构思')
        focus=plan.get('重点',[])
        need(isinstance(focus,list) and all(x in 选法.NAMES for x in focus)
             and len(set(focus))==len(focus),'整场重点须为不重复的基础库方向')
        need(isinstance(plan.get('检索单'),dict),'缺整场检索单')
    title=fulltext(scene,'场')
    need(isinstance(source,str) and source.strip(),'缺独立原戏')
    need(expected is None or title==expected,'清单场次不符 '+title)
    fulltext(scene,'现场')
    fields(scene.get('底单',{}),' '.join(COMMON))
    beats=scene.get('节拍')
    need(isinstance(beats,list) and beats, title+' 缺节拍')
    errors=[]
    rows=[]
    seen=set()
    covered=set()
    placed=set()
    pieces=[]
    for b in beats:
        extra=' 等级 删减检验 呼应理由 拍法记录' if enhanced and '沿用' not in b else ''
        fields(b,'编号 原戏 问题 检索单 精读 回退技法 降级理由 比较 核实 落稿 镜头 沿用 沿用理由'+extra)
        if enhanced:
            need(b.get('等级','一般') in ('一般','情绪','揭示','高潮'),'等级应为一般、情绪、揭示或高潮')
        code=fulltext(b,'编号')
        need(re.fullmatch(r'[A-Za-z0-9_-]+',code) and code==b['编号'] and code not in seen,'编号重复或格式错误 '+code)
        seen.add(code)
        pieces.append(fulltext(b,'原戏'))
    if norm(''.join(pieces))!=norm(source):
        errors.append('原戏覆盖不全或次序不同，须逐拍原文连续覆盖指定范围')
    if errors and collect:
        raise ValueError(errors[0])
    if only:
        need(collect and only<=(seen|({'整场'} if enhanced else set())),'仅检索时可选已有编号')
    if session is None:
        session=open_session()
    valid=set()
    book={}
    reviewed=[]
    context={}
    if enhanced and (not only or '整场' in only):
        # 整场只提供结构参考。采用必须在具体节拍的证据和知情条件下重查。
        query=dict(plan['检索单'])
        query.setdefault('检索范围',['L3','L2'])
        whole=dict(编号='整场',问题=plan['构思'],原戏=source,等级='整场',检索单=query)
        if '精读' in plan:
            whole['精读']=plan['精读']
        record=evidence(scene,whole,path,collect,session,preview)
        reviewed.append((record,[]))
        context=dict(构思=plan['构思'],结构参考=list(record.get('建议精读',record['正文'])),状态=record.get('降级','预览' if preview else '实查'))
        if collect:
            context['正文']=dict(record['正文'])
            context['详情']={k:record['候选'][k] for k in record.get('建议精读',context['正文'])}
            选法.present(context,record,book)
        else:
            context['实查摘要']=digest(record)
    earlier=set()
    for b in beats:
        code=b['编号']
        if only and code not in only:
            earlier.add(code)
            continue
        try:
            if '沿用' in b:
                need(not {'问题','检索单','精读','比较','回退技法','降级理由'} & b.keys(),'有新决定必须另查')
                fulltext(b,'沿用理由')
                need(b['沿用'] in valid or (only and b['沿用'] in earlier),
                     '只可沿用本场已核的前一关键拍')
                row=dict(编号=code,沿用=b['沿用'],理由=b['沿用理由'])
            else:
                record=evidence(scene,b,path,collect,session,preview)
                row=dict(编号=code,状态=record.get('降级','预览' if preview else '实查'),实读=list(record['正文']))
                if collect:
                    row.update(可选用法=list(record['候选']),详情={k:record['候选'][k] for k in record.get('建议精读',record['正文'])},
                               正文=record['正文'],待核=record.get('预检',{}).get('待导演核对',[]),
                               未映射=record.get('预检',{}).get('未映射',[]))
                    if enhanced:
                        选法.present(row,record,book)
                    if '专业正文' in record:
                        row['专业正文']=record['专业正文']
                else:
                    row['实查摘要']=digest(record)
                    row['选定']=decision(b,record)
                    if enhanced:
                        row['删减检验']=fulltext(b,'删减检验')
                        if '拍法记录' in b:
                            labels=b['拍法记录']
                            need(isinstance(labels,dict) and set(labels)<=set(选法.GROUPS),'拍法记录须按专业方向填写')
                            row['拍法记录']={g:fulltext(labels,g) for g in labels}
                        if '呼应理由' in b:
                            row['呼应理由']=fulltext(b,'呼应理由')
                    row['比较']=b['比较']
                    row['核实']=b['核实']
                    row['落稿']=b.get('镜头') if shots is not None else b.get('落稿')
                    if '降级' in record:
                        row['降级理由']=b['降级理由']
                if enhanced:
                    row['等级']=b.get('等级','一般')
                    reviewed.append((record,[] if collect else b['比较']))
                valid.add(code)
            if not collect:
                if shots is not None:
                    anchors=b.get('镜头')
                    need(isinstance(anchors,dict) and anchors,'须逐镜写出落稿原句')
                    for n,quote in anchors.items():
                        need(n in shots and isinstance(quote,str) and len(norm(quote))>=4 and quote in shots[n],
                             '镜 '+str(n)+' 缺实际画面或声音原句')
                        need((n,norm(quote)) not in placed,'不能重复使用同一稿句')
                        placed.add((n,norm(quote)))
                        covered.add(n)
                else:
                    quote=fulltext(b,'落稿')
                    need(len(norm(quote))>=4 and quote in draft and norm(quote) not in placed,'缺该拍独立的落稿原句')
                    placed.add(norm(quote))
                if '沿用' in b:
                    row['落稿']=b.get('镜头') if shots is not None else b.get('落稿')
            rows.append(row)
        except (OSError,ValueError,KeyError,TypeError,AttributeError,subprocess.SubprocessError) as exc:
            errors.append(code+' '+str(exc))
    if shots is not None and not collect and set(shots)-covered:
        errors.append('未核镜次 '+','.join(sorted(set(shots)-covered)))
    out=dict(场=title,原戏摘要=digest(source),清单摘要=digest(scene),
                稿件摘要=None if collect else digest([draft,shots]),动作='检索' if collect else '签收',节拍=rows,错误=errors,
                结论='未通过' if errors else '已取证，尚未签收' if collect else
                '降级交付' if any(r.get('状态') in ('缺库','入口故障','无命中') for r in rows) else '通过')

    if enhanced:
        out.update(整场=context,方向检查=选法.overview(source,focus,[r for r,_ in reviewed]),
                   统计=选法.statistics(reviewed),范围='局部' if only else '全场')
        if preview:
            out.update(动作='预览',结论='未通过' if errors else '仅预览，未读原文且未取证')
        elif collect:
            out['原文集']=book
            out['用法提示']='联想仅供试查。要采用须按本拍实际目的重查，正文按卡号见原文集。'
        else:
            out['重复提醒']=选法.history([out])['重复提醒']
    return out


def project(path, scenes, records, originals=None):
    base=path if path.is_dir() else path.parent
    failed=[]
    if originals is not None:
        need(list(originals)==[name for name,_ in scenes],'原稿场号与采用稿不符，无法自动绑定节拍')
    session=open_session()
    reports=[]
    for key,script in scenes:
        need(Path(key).name==key and '/' not in key and '\\' not in key,'无效场号')
        plan=base/'.导演核对'/(key+'.json')
        shots={str(n):'\n'.join([d['入镜'],d['画面'],d['声音'],d['拍法']])
               for sc,n,sec,d,site,body in records if sc==key}
        try:
            data=verify_scene(plan,originals[key] if originals is not None else script,script,shots or None,expected=key,session=session)
            reports.append(data)
            print('节拍核对 '+dump(data),file=sys.stderr)
            failed.extend(key+' '+e for e in data['错误'])
        except (OSError,ValueError,KeyError,TypeError) as exc:
            failed.append(key+' '+str(exc))
    if not failed and any('统计' in d for d in reports):
        print('全稿武器库 '+dump(选法.history(reports)),file=sys.stderr)
    need(not failed,'交稿未通过。'+'；'.join(failed))


def scene_text(path, name):
    text=path.read_text(encoding='utf-8-sig')
    headings=list(re.finditer(r'^##[ \t　]+(场[^\s｜|]+).*$',text,re.M))
    if not headings:
        return text.strip()
    matches=[i for i,h in enumerate(headings) if h[1]==name]
    need(len(matches)==1,'请给原文中唯一的场号，或只传要处理的原文片段')
    i=matches[0]
    body=text[headings[i].end():headings[i+1].start() if i+1<len(headings) else None]
    return re.sub(r'<a\s+id="([^"]+)"></a>', '',body).strip()


def outline(title, text, markers):
    need(title and title.strip(),'缺 --场')
    chunks=[]
    for end in markers:
        need(end.strip() and text.count(end)==1,'分界须为本场剩余原文中唯一的末尾原句 '+end)
        first,end, text=text.partition(end)
        chunks.append((first+end).strip())
    if text.strip():
        chunks.append(text.strip())
    need(chunks,'原戏为空')
    return dict(场=title,现场='',底单={'依据':[],'条件':[]},
        整场=dict(构思='',重点=[],检索单={'directorial_intent':{'intention':{'主目的':'','依据':['原戏']}}}),节拍=[
        dict(编号='B%02d'%n,原戏=body,问题='',等级='一般',检索单={'directorial_intent':{'intention':{'主目的':'','依据':['原戏']}}})
        for n, body in enumerate(chunks,1)])


def main():
    cli=argparse.ArgumentParser(description=__doc__,allow_abbrev=False)
    cli.add_argument('动作',choices=['建单','预览','检索','核对'])
    cli.add_argument('清单',type=Path)
    cli.add_argument('--原戏',type=Path,required=True,help='当前处理范围的原文，含所有节拍')
    cli.add_argument('--稿件',type=Path,help='局部交稿正文')
    cli.add_argument('--只查',action='append',help='重查的节拍编号，可重复')
    cli.add_argument('--场',help='建单时的场号')
    cli.add_argument('--分界',action='append',default=[],help='在唯一原句之后分拍，可重复')
    cli.add_argument('--前场',type=Path,action='append',help='已通过核对的前场 JSON 报告，按顺序传入，可重复')
    cli.add_argument('--精简',action='store_true',help='仅预览。列待决问题、建议精读及条件，保留错误，不替代读正文')
    args=cli.parse_args()
    need(not args.精简 or args.动作=='预览','精简仅用于预览，不得省略验收正文')
    if args.动作=='建单':
        need(args.场 and not args.只查 and not args.稿件 and not args.前场,'建单请给 --场 和 --原戏')
        data=outline(args.场,scene_text(args.原戏,args.场),args.分界)
        args.清单.parent.mkdir(exist_ok=True,parents=True)
        with args.清单.open('x',encoding='utf8') as stream:
            stream.write(json.dumps(data,ensure_ascii=False,indent=2)+'\n')
        print('已建单，待填写现场、问题与检索单。共',len(data['节拍']),'拍。')
        return 0
    need(not args.场 and not args.分界,'场与分界仅用于建单')
    collect=args.动作 in ('检索','预览')
    need(collect or (args.稿件 and not args.只查),'交稿必须给 --稿件 并检查全部节拍')
    previous=[load(p) for p in args.前场 or []]
    names=选法.check_reports(previous)
    title=load(args.清单)['场']
    need(title not in names,'前场不可包含本场')
    report=verify_scene(args.清单,scene_text(args.原戏,title),
                        args.稿件.read_text(encoding='utf-8-sig') if args.稿件 else None,
                        collect=collect,only=set(args.只查 or []),preview=args.动作=='预览')
    if previous:
        memory=选法.history(previous)
        if collect:
            report['前场已用']=memory['已用拍法']
            for row in report['节拍']:
                row['前场同卡']=[k for k in row.get('候选索引',{}) if k.partition('@')[0] in memory['已用拍法']]
        elif not report['错误']:
            report['跨场盘点']=选法.history(previous+[report])
    if args.精简:
        questions={beat['编号']:beat.get('问题') for beat in load(args.清单)['节拍']}
        for row in [*report['节拍'],report.get('整场',{})]:
            row.pop('候选索引',None)
            if row.get('编号') in questions:
                row['问题']=questions[row['编号']]
            for idea in row.get('联想',[]):
                idea.pop('线索',None)
            for key,detail in row.get('详情',{}).items():
                row['详情'][key]={k:v for k,v in detail.items() if k in ('状态','做法','冲突','待核') and v}
        for field in ('统计','原文集','用法提示','原戏摘要','清单摘要','稿件摘要'):
            report.pop(field,None)
        report['方向检查']=[v for v in report.get('方向检查',[]) if v['建议']!='无需展开']
    print(json.dumps(report,ensure_ascii=False,indent=None if args.精简 else 2))
    return int(bool(report['错误']))


if __name__=='__main__':
    try:
        sys.exit(main())
    except (ValueError,KeyError,TypeError,AttributeError,OSError,subprocess.SubprocessError) as e:
        print(json.dumps(dict(结论='未通过',错误=[str(e)]),ensure_ascii=False))
        sys.exit(1)

