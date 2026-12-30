"""区分场内事实、创作要求、可见证据、假设和未知。只在有语义的槽位取词。"""
import re
from collections import defaultdict
from copy import deepcopy, copy
from 编目 import DIMS, LABELS, need, words, filled
from 通道复核 import site_statement, measure, obstruction

STATES = {'具备','不具备','待核','冲突','无关'}
DIRECTIONS = {'观众领先','同步发现','人物领先','持续未知','误判','多人信息差'}
FIELDS = set('版本 调用方 示例性质 请求编号 范围 依据 directorial_intent 条件 必守 偏好 检索范围 禁用 检索词 五问 锁定 已核前提 仅已核实 全匹配 扩展 同镜 技巧 取段 逐镜 禁止效果'.split())
SOURCES = {
    '剧本':'剧情事实','示例剧本':'剧情事实','原剧本':'剧情事实','原文':'剧情事实',
    '创作要求':'用户要求','示例创作要求':'用户要求','用户指定':'用户要求',
    '现场勘察':'现场实测','素材实查':'现场实测','图像':'图片证据','场景图':'图片证据','实图':'图片证据',
    '导演推断':'导演推断','推断':'导演推断','未知':'未知条件','待核':'未知条件',
    '模拟读图':'模拟证据','模拟反向图与尺度记录':'模拟证据','试排':'排演',
}
KINDS = set('剧情事实 用户要求 图片证据 导演推断 未知条件 现场实测 音轨 排演 模拟证据'.split())
# 这些槽位只说明来源、主体或因果，不能作为正向检索词。
FORBID = ('禁用','禁止','禁止项','避免','避免效果','应避免的效果','应避免','禁忌')
SKIP = set('依据 来源 情况 事项 主体 人物名 依附人物 事实 对象 推断 假设 未知 待核 限定 身份原文'.split()) | set(FORBID)


def listof(x):
    return x if isinstance(x,list) else [x]


def strings(v):
    if isinstance(v,str):
        yield v
    elif isinstance(v,list):
        for x in v:
            yield from strings(x)
    elif isinstance(v,dict):
        for name,x in v.items():
            if name not in SKIP:
                yield from strings(x)


def restrictions(value):
    if isinstance(value,dict):
        for name,x in value.items():
            if name in FORBID:
                items=list(strings(x))
                need(items or x in (None,[]),'限制项应写明原话 '+name)
                yield from (('效果' if name in ('应避免的效果','避免效果') else '技巧',item) for item in items)
            elif name not in ('推断','假设','未知','待核'):
                yield from restrictions(x)
    elif isinstance(value,list):
        for x in value:
            yield from restrictions(x)


def check_refs(v, refs):
    if isinstance(v,dict):
        if '依据' in v:
            need(set(words(v['依据'],'依据'))<=refs.keys(),'引用不存在的依据')
        for name,t in v.items():
            if name=='强度' and t is not None:
                need(type(t) in (float,int) and 1<=t<=10,'相对强度应在 1 至 10')
            check_refs(t,refs)
    elif isinstance(v,list):
        for t in v:
            check_refs(t,refs)


def evidence(req):
    refs={}
    need(isinstance(req.get('依据',[]),list),'依据应为数组')
    for r in req.get('依据',[]):
        need(isinstance(r,dict),'依据项应为对象')
        filled(r,'编号 来源 内容','依据')
        key=r['编号']
        need(key not in refs,'依据编号重复 '+key)
        origin=SOURCES.get(r['来源'].strip(),r['来源'].strip())
        for fld in ('机位','覆盖','尺度','可见区域','图号'):
            need(isinstance(r.get(fld),str) or r.get(fld) is None,key+' 的'+fld+'应为文本')
        kind=r.get('类别',origin)
        need(isinstance(kind,str) and kind in KINDS,'请用类别注明证据性质 '+key)
        need(origin not in KINDS or kind==origin,'来源与证据类别不一致 '+key)
        if '文件摘要' in r:
            need(isinstance(r['文件摘要'],str) and re.fullmatch('[0-9a-f]{64}',r['文件摘要']),key+' 图档摘要无效')
        if '原图像素' in r:
            x=r['原图像素']
            need(isinstance(x,list) and len(x)==2 and all(type(n) is int and n>0 for n in x),key+' 原图像素应为正整数宽高')
        for f in ('文件名','编码'):
            if f in r:
                filled(r,f,key)
        if '场地说明' in r:
            need(r['场地说明'] in ('只述需求','给定条件') and kind=='用户要求','场地说明只用于区分用户要求中的只述需求与给定条件')
        if kind=='图片证据':
            filled(r,'图号 可见区域',key)
        if '可见性' in r:
            need(kind in ('图片证据','模拟证据') and isinstance(r['可见性'],dict)
                 and all(v in ('可见','不可见','画外','遮挡','待核') for v in r['可见性'].values()),
                 key+' 的可见性应逐对象填可见、不可见、画外、遮挡或待核')
        refs[key]=dict(r,类别=kind)
    return refs


def inspect_conditions(req, refs, db):
    def scope(e):
        # 条件有明示位置时用该位置。否则从有效证据继承，避免把甲机位的记录改成乙机位。
        locations={refs[code].get('机位') for code in e.get('有效依据',[]) or e.get('依据',[])}
        cameras=(e['机位'],) if e.get('机位') else tuple(sorted(k for k in locations if k))
        return (cameras,e.get('对象'))
    rows=defaultdict(list)
    given=req.get('条件',[])
    need(isinstance(given,list),'条件应为数组')
    for entry in given:
        need(isinstance(entry,dict),'条件项应为对象')
        filled(entry,'条件 状态','条件')
        need(not {'被更正','有效状态','有效依据','核查','净空复核'}.intersection(entry),'条件输入不得含派生的核查或被更正标记')
        for which in ('机位','对象','限定','更正理由'):
            if which in entry:
                filled(entry,which,'条件')
        check_refs(entry,refs)
        key,st=entry['条件'],entry['状态']
        need(key in db,'未知现场条件 '+key)
        need(st in STATES,'未知条件状态 '+st)
        group=db[key]['分组']
        notes=[]
        sources=[refs[x] for x in entry.get('依据',[])]
        valid=[]
        derived={}
        contrary=False
        for s in sources:
            kind=s['类别']
            if kind in ('未知条件','导演推断'):
                notes.append(s['编号']+' 只属'+kind)
                continue
            if entry.get('机位') and (s.get('机位') or kind in ('图片证据','模拟证据')) and s.get('机位')!=entry['机位']:
                notes.append(s['编号']+' 与条件所指机位不同或未表明机位')
                continue
            if kind=='用户要求' and group=='机位与路径' and not site_statement(s,key,st):
                notes.append(s['编号']+' 没有明确说明通路状态。所需距离和车身尺寸不能代证场地，明确给定的空间另列给定条件')
                continue
            if kind in ('图片证据','模拟证据'):
                target=entry.get('对象',key)
                visibility=s.get('可见性',{}).get(target,s.get('可见性',{}).get(key))
                if visibility in ('不可见','画外','遮挡','待核'):
                    notes.append(s['编号']+' 无法从该图确认 '+target+'，原标注为'+visibility)
                    contrary|=st=='具备' and key=='空位可见' and visibility!='待核'
                    continue
                if visibility=='可见' and st=='不具备' and key=='空位可见':
                    contrary=True
                    notes.append(s['编号']+' 明示可见与申报不符')
                    continue
                # 只拦截少量明确否定，不能把“看不到”理解成现场没有。
                objects={'空位可见':'空座|空位|座位|座椅|椅子|空椅|对座',
                         '后退通道':'机后|后退通道|退路|机器后方|机位后方',
                         '视线通路':'视线|相互眼位','可见细节':'文字|笔迹|字迹|细节|屏幕'}
                if key in objects:
                    obj='(?:'+objects[key]+')'
                    neg='(?:看不见|看不到|看不清|不可见|未拍到|拍不到|不在画[内里]|不在画面中|画外|被挡住|被遮住|被遮挡|不入画|无法辨认|未覆盖)'
                    if re.search(neg+'[^。；，、]{0,10}'+obj+'|'+obj+'[^。；，、]{0,7}'+neg,
                                 s['内容']+'。'+(s.get('可见区域') or '')):
                        notes.append(s['编号']+' 描述未覆盖或明确否认 '+key)
                        contrary|=st=='具备' and key=='空位可见'
                        continue
                if group in ('剧情与前后镜','声音与听点','设备与素材') or key in ('连续动作','可切回原构图','出口可闭合','连续移动亮点','可见反馈'):
                    notes.append(s['编号']+' 单靠静帧不能确认'+key)
                    continue
                if group=='机位与路径':
                    # 兼容旧模拟草案只允许据明说的墙体封闭退路。缺资料的图绝不放行路径。
                    old_wall=(kind=='模拟证据' and s['来源']=='模拟反向图与尺度记录' and
                              not {'尺度','覆盖','机位'}.intersection(s) and key=='后退通道' and st=='不具备'
                              and re.search('紧靠墙壁|无法退机|不能退机',s['内容']))
                    def specified(field):
                        text=s.get(field)
                        return isinstance(text,str) and text.strip() and not re.search(
                            '未知|不明|未核|待核|未量|未测|待量|不清|无法|未标|未提供|不详|^无$|^不确定$',text.strip())
                    blocked=specified('尺度') and specified('机位') and obstruction(s,key)
                    if blocked:
                        notes.append(s['编号']+' 同机位必经处可见实体横断，不能据此推测被挡区域的净空')
                        contrary|=st=='具备'
                    if not (old_wall or blocked or specified('尺度') and specified('机位') and s.get('覆盖')=='完整'):
                        notes.append(s['编号']+' 未同时标明同机位、完整覆盖和尺度')
                        continue
            if st=='具备' and ((group=='设备与素材' and kind=='用户要求') or
                    (key in ('慢放素材','整段同期','过程素材','身体固定条件','变形还原条件','镜头倾角可调') and kind!='现场实测')):
                notes.append(s['编号']+' 需设备或素材实查。剧本、愿望和排练不能替代器材与实录核对')
                continue
            if st=='具备' and kind=='用户要求' and group in ('机位与路径','声音与听点','表演与道具'):
                notes.append(s['编号']+' 按题设规划，开拍或剪接前还要核实现场和素材')
            if key=='前场原声' and st=='具备' and kind not in ('音轨','现场实测'):
                notes.append(s['编号']+' 需可核的音轨或原声素材实查记录，文字要求与试排不等于原录音')
                continue
            if kind=='音轨' and group!='声音与听点':
                notes.append(s['编号']+' 声音不能单独证明画面条件')
                continue
            if kind=='剧情事实' and (group in ('设备与素材','机位与路径') or key in ('环境底声','前场原声')):
                notes.append(s['编号']+' 剧情不证明实测或录音存在')
                continue
            valid.append(s['编号'])
        if '直线复核' in entry:
            check=measure(entry,refs,valid)
            derived['净空复核']=check
            if check['结果']=='不足':
                notes.append('平面余量不足 '+','.join(check['不足方向']))
                if st in ('具备','待核'):
                    st='冲突' if st=='具备' else '不具备'
            elif check['结果']=='待核':
                notes.append('直移缺同机位净空证据 '+','.join(check['缺证方向']))
                if st=='具备':
                    st='待核'
        if contrary:
            st='冲突'
        if st in ('具备','不具备') and not valid:
            notes.append('无可核依据，保留原申报')
            st='待核'
        if '更正依据' in entry:
            prior=words(entry['更正依据'],key+' 更正依据')
            need(prior and set(prior).isdisjoint(valid) and any(refs[n]['类别'] in ('用户要求','现场实测') for n in valid) and
                 st in ('具备','不具备') and isinstance(entry.get('更正理由'),str) and entry['更正理由'].strip(),
                 '明确更正需有新的用户要求或实测、被更正编号及理由')
            applied=set()
            for r in rows[key]:
                if ('被更正' not in r and set(r['有效依据']) and set(r['有效依据'])<=set(prior)
                        and scope(r)==scope(dict(entry,有效依据=valid))):
                    r['被更正']=valid
                    applied.update(r['有效依据'])
            need(applied==set(prior),'更正依据与原记录不符，须同一机位、同一对象 '+key+'。只能更正原记录的有效依据。对待核项补证时直接追加条件。')
        rows[key].append(dict(entry,有效状态=st,有效依据=valid,核查=notes,**derived))
    result={}
    for key,entries in rows.items():
        states={e['有效状态'] for e in entries if '被更正' not in e}
        if '冲突' in states or {'具备','不具备'}<=states:
            status='冲突'
        elif '不具备' in states:
            status='不具备'
        elif '具备' in states:
            # 不同对象、不同机位的正证不可相互替代。同一目标若已有正证，可解除先前的未知。
            active=[e for e in entries if '被更正' not in e]
            wanted={scope(e) for e in active if e['有效状态']=='待核' and any(scope(e))}
            established={scope(e) for e in active if e['有效状态']=='具备'}
            status='待核' if wanted-established else '具备'
        elif '待核' in states:
            status='待核'
        else:
            status='无关'
        result[key]=dict(状态=status,记录=entries,判据=db[key]['取证'])
        if status=='具备':
            cams={name for e in entries if '被更正' not in e and e['有效状态']=='具备' for name in scope(e)[0]}
            if cams:
                result[key]['已证机位']=sorted(cams)
    return result


def scoped(raw,base=None):
    """单一序列下，范围.镜次缩写只约束本次给出的禁用、同镜及条件。"""
    if not isinstance(raw.get('范围'),dict) or '镜次' not in raw['范围']:
        return raw
    out=deepcopy(raw)
    context=base or {}
    num=out['范围']['镜次']
    seq=out['范围'].get('序列',context.get('范围',{}).get('序列'))
    if not seq:
        seqs={k for r in (out,context) for k in [*r.get('技巧',[]),*r.get('取段',{}),*r.get('已核前提',[])]
              if isinstance(k,str) and k.startswith('SEQ_')}
        need(len(seqs)==1,'范围.镜次要指明唯一范围.序列，剧本自有镜号用范围.节拍')
        seq=next(iter(seqs))
    # 缩写只解释一次。规范单把本次约束转入逐镜，不让后续读取把原全局条件缩成一镜。
    out['范围'].pop('镜次')
    out['范围']['序列']=seq
    item=dict(序列=seq,镜次=num)
    for k in ('禁用','同镜','条件'):
        if k in out:
            item[k]=out.pop(k)
    if len(item)>2 or not any(v.get('序列')==seq and v.get('镜次')==num for v in out.get('逐镜',[])):
        out.setdefault('逐镜',[]).append(item)
    return out


def revise(base, patch):
    """修订单不覆盖已锁剧情。证据只能追加；同一条件的反证并列，非覆盖。"""
    need(isinstance(patch,dict) and isinstance(base,dict),'修订应为对象')
    if '镜次' in base.get('范围',{}) and '逐镜' not in patch and '范围' not in patch:
        patch=dict(patch,范围={k:v for k,v in base['范围'].items() if k in ('镜次','序列')})
    base=scoped(base)
    patch=scoped(patch,base)
    allowed=set('版本 请求编号 directorial_intent 依据 条件 必守 偏好 禁用 范围 五问 检索词 取段 逐镜 禁止效果 同镜'.split())
    need(set(patch)<=allowed,'修订含受保护字段 '+','.join(sorted(set(patch)-allowed)))
    need(patch.get('版本','1.0')==base.get('版本','1.0'),'修订版本与原单不一致')
    out=deepcopy(base)
    def changed(old,new):
        if not isinstance(new,dict) or not isinstance(old,dict):
            return deepcopy(new)
        result=deepcopy(old)
        for field,value in new.items():
            if field=='依据':
                result[field]=list(dict.fromkeys(old.get(field,[])+words(value,'依据')))
            else:
                result[field]=changed(old.get(field),value)
        return result
    for k,v in patch.items():
        if k in ('依据','条件','必守','禁用','逐镜','禁止效果','同镜'):
            need(isinstance(v,list),k+' 应为数组')
            out.setdefault(k,[]).extend(v)
        elif k=='取段':
            need(isinstance(v,dict),'取段应为对象')
            out.setdefault(k,{}).update(deepcopy(v))
        elif k=='五问':
            need(isinstance(v,dict),'五问应为对象')
            locked=set(base.get('锁定',[]))|{'观众已知'}
            previous=base.get(k,{})
            for name,x in v.items():
                if name in locked or k in locked:
                    need(x==previous.get(name),'锁定内容冲突 '+name)
                need(name in ('观众已知','下一件事','注意对象','感受','镜尾变化') or name in previous,
                     '五问的修订键未定义 '+name)
                need(isinstance(x,str) and x.strip(),'五问修订须写明新判断 '+name)
                out.setdefault(k,{})[name]=x
        elif k in ('directorial_intent','范围'):
            need(isinstance(v,dict),k+' 应为对象')
            locked=set(base.get('锁定',[]))|{'narrative','relationship','场','接前','接后'}
            for name,x in v.items():
                if name in locked and out.get(k,{}).get(name) is not None:
                    previous=out[k][name]
                    # 可校正索引词，仍锁定事件顺序与关系事实。用户显式锁定维度时连词也不得改。
                    reword=(name in ('narrative','relationship') and name not in base.get('锁定',[])
                            and isinstance(x,dict) and isinstance(previous,dict)
                            and any(a not in ('检索词','依据') for a in previous)
                            and all(a=='检索词' or a in previous and value==previous[a] for a,value in x.items()))
                    need(previous==x or reword,'锁定内容冲突 '+name)
                if k=='directorial_intent':
                    x=changed(out.get(k,{}).get(name),x)
                    need(set(restrictions(out.get(k,{}).get(name)))<=set(restrictions(x)),
                         '不得通过替换维度撤销原有限制 '+name)
                out.setdefault(k,{})[name]=x
        else:
            out[k]=v
    return out


class Request:
    def __init__(self,req,kb):
        need(isinstance(req,dict),'检索单应为对象')
        req=scoped(req)
        need(not set(req)-FIELDS,'未知顶层字段 '+str(sorted(set(req)-FIELDS)))
        need(req.get('版本','1.0')=='1.0','仅支持版本 1.0')
        for key in ('调用方','示例性质','请求编号'):
            if key in req:
                filled(req,key,'检索单')
        need(isinstance(req.get('五问',{}),dict),'五问应为对象')
        for key in ('必守','偏好','禁用','已核前提','锁定','检索范围','同镜','技巧','禁止效果'):
            words(req.get(key,[]),key)
        for key in ('仅已核实','全匹配','扩展'):
            need(type(req.get(key,False)) is bool,key+' 应为布尔值')
        need(isinstance(req.get('请求编号',''),str) and isinstance(req.get('范围',{}),dict),'编号或范围类型错误')
        self.raw=req
        self.refs=evidence(req)
        self.conditions=inspect_conditions(req,self.refs,kb.data['条件'])
        self.kb=kb
        self.terms={}
        self.subjects=[]
        self.context=defaultdict(list)
        self.unmapped=[]
        self.pending=[]
        self.block=[]
        self.facts=[]
        self.times=set()
        self.direction=set()
        self.banned=set()
        self.effects=set()
        self.preferred=[]
        self.shots={}
        self.concurrent={kb.resolve(x) for x in req.get('同镜',[])}
        self.pins=set()
        self.expand=req.get('扩展',False)
        self.layers=set()
        for x in req.get('检索范围',[]):
            token=x.split()[0]
            need(token in ('L1','L2','L3','关联案例','案例'),'无效检索范围 '+x)
            if token.startswith('L'):
                self.layers.add(token)
        for k in req.get('技巧',[]):
            self.pins.add(kb.resolve(k))
        for k in req.get('禁用',[]):
            self.ban(k)
        for key in req.get('禁止效果',[]):
            self.ban_effect(key)
        for k in sorted(self.concurrent):
            need(kb.cards[k]['层']=='L1','同镜请按同一时刻实际使用的单项填写')
            if k in self.banned:
                self.block.append('同镜要求使用已禁用的 '+k)
        self.block.extend(kb.collisions(self.concurrent))
        self.confirmed=set()
        for k in req.get('已核前提',[]):
            code,_,branch=k.partition('@')
            resolved=kb.resolve(code)
            self.confirmed.add(resolved+('@'+branch if branch else ''))
            need(not branch or any(b['键']==branch for b in kb.usages(resolved)),'已核前提的用法不存在 '+k)
        need(isinstance(req.get('取段',{}),dict),'取段应为对象')
        for k,numbers in req.get('取段',{}).items():
            card=kb.cards.get(k,{})
            need(card.get('层')=='L3' and isinstance(numbers,list) and numbers and
                 all(type(n) is int and 1<=n<=len(card['镜序']) for n in numbers)
                 and numbers==sorted(set(numbers)),'取段应为原序列中递增的镜次数组')
        need(isinstance(req.get('逐镜',[]),list),'逐镜应为数组')
        for local in req.get('逐镜',[]):
            need(isinstance(local,dict) and set(local)<=set('序列 镜次 禁用 同镜 条件'.split()),'逐镜只可指定序列、镜次、禁用、同镜和局部条件')
            code,n=local.get('序列'),local.get('镜次')
            need(code in kb.cards and kb.cards[code]['层']=='L3' and type(n) is int
                 and 1<=n<=len(kb.cards[code]['镜序']),'逐镜作用域无效或镜次越界')
            need(code not in req.get('取段',{}) or n in req['取段'][code],'局部限制落在取段之外')
            edits=self.shots.setdefault((code,n),defaultdict(list))
            for field in ('禁用','同镜','条件'):
                need(isinstance(local.get(field,[]),list),'逐镜的'+field+'应为数组')
                if field!='条件':
                    words(local.get(field,[]),'逐镜'+field)
                edits[field].extend(local.get(field,[]))
        intent=req.get('directorial_intent',{})
        need(isinstance(intent,dict),'directorial_intent 应为对象')
        for dim,value in intent.items():
            need(dim in DIMS,'未知维度 '+dim)
            need(value is None or isinstance(value,(str,list,dict)),dim+' 应为文本、列表、对象或 null')
            if value is None:
                continue
            check_refs(value,self.refs)
            for kind,x in restrictions(value):
                (self.ban_effect if kind=='效果' and x not in kb.names else self.ban)(x)
            for part in listof(value):
                need(isinstance(part,(dict,str)),dim+' 维度值无效')
                if isinstance(part,dict):
                    if dim=='information_control':
                        self.information(part)
                if isinstance(part,dict):
                    self.read_slots(dim,part)
                else:
                    self.add(dim,part,'显式')
        for token in words(listof(req.get('检索词',[])),'检索词'):
            need(isinstance(token,str) and '=' in token,'检索词应写为 维度=词')
            label,s=token.split('=',1)
            need(label in LABELS,'未知维度 '+label)
            self.add(LABELS[label],s,'显式')
        for token in req.get('偏好',[]):
            name,_,value=token.partition('=')
            dims=[LABELS[name]] if _ and name in LABELS else ['rhythm','style']
            text=value if _ else token
            mapped=[]
            for dim in dims:
                t=kb.lookup.get((dim,text))
                if t:
                    self.add(dim,text,'偏好',quiet=True)
                    mapped.append(dim+'='+t)
            if token in kb.names:
                mapped.append(kb.resolve(token))
            self.preferred.append(dict(原词=token,采用=mapped,说明='仅参与排序' if mapped else '未映射，保留原话由导演比较'))
        for rule in req.get('必守',[]):
            self.guard(rule)
        self.intent_terms={(d,t) for (d,t),meta in self.terms.items() if meta['来源']!='偏好'}
        for d,t in sorted(self.effects):
            if ((d,t) in self.intent_terms and self.terms[d,t]['来源']!='偏好'
                    or d=='information_control' and t=='先声后画' and ('intention',t) in self.intent_terms):
                self.block.append('同时要求并禁止 '+t)
        for d,word in sorted(self.intent_terms):
            if d=='information_control' and self.terms[d,word]['来源']!='偏好':
                if word in DIRECTIONS:
                    self.direction.add(word)
                elif word in ('延迟揭示','起幅可见'):
                    self.times.add(word)
        if '持续未知' in self.direction and '起幅可见' in self.times:
            self.block.append('同一事实不能起幅即可辨又要求本段持续未知')
        if len(self.direction)>1 or len(self.times)>1:
            self.block.append('同一主事实的揭示要求互斥，请按事实和节拍分单')
        need(sum(s.get('主项') is True for s in self.facts)<=1,'每节拍至多一个主项')
        if self.direction and self.facts:
            active=next((s for s in self.facts if s.get('主项')),self.facts[0])
            if not any(active.get(k) for k in ('当事人','人物','知情人','各方')) or not any(
                    active.get(k) for k in ('时点','揭示时点','窗口','阶段')):
                self.pending.append('信息事项缺当事人或时点，不能凭方向定案')
        if self.direction and not self.facts:
            self.pending.append('未绑定信息事项，补充具体事实、当事人和时点')
        if ('information_control','知情差') in self.intent_terms and not self.direction:
            self.pending.append('知情差方向未知，不假定观众领先')
        self.views={t for d,t in self.intent_terms if d=='perspective'}
        self.focus_person=None
        self.leading_allowed=False
        self.leader_proven=False
        for point in listof(intent.get('perspective')):
            if not isinstance(point,dict) or point.get('依附人物') is None:
                continue
            filled(point,'依附人物','视角')
            if self.focus_person and self.focus_person!=point['依附人物']:
                self.pending.append('有多个依附人物，分拍核各自视野和知情范围')
            self.focus_person=point['依附人物'].strip()
        if self.views & {'限知','主观视线'} and '观众领先' in self.direction:
            active=next((s for s in self.facts if s.get('主项')),self.facts[0] if self.facts else {})
            anchor=self.focus_person
            compare=active.get('落后方',active.get('当事人',active.get('人物',[])))
            names={p.strip() for t in listof(compare) if isinstance(t,str)
                   for p in re.split('[、，,与和及/]|以及',t) if p.strip() and p.strip()!='观众'}
            if not anchor or anchor in names:
                self.block.append('同一事实要求限于该人物所知又让观众领先，须分事实或改权限')
            else:
                # 与观众比较的可能是第三人。只凭两个人名不同，不能直接认定视点人物已经知情。
                self.leading_allowed=True
                known={v for v in listof(active.get('知情人',[])) if isinstance(v,str)}
                sources=active.get('依据',[])
                if not sources:
                    for field in listof(intent.get('information_control')):
                        if isinstance(field,dict) and active in field.get('事项',[]):
                            sources=field.get('依据',[])
                            break
                state=active.get('知情',{}).get(anchor)
                self.leader_proven=bool(names and (state=='已知' or not state and anchor in known)
                    and any(self.refs[e]['类别'] in ('剧情事实','用户要求') for e in sources))
                if state=='未知':
                    self.block.append('依附人物尚不知情，不能替观众越过其限知范围')
                elif not self.leader_proven:
                    self.pending.append('核实依附人物「'+anchor+'」此时是否已知主事实，另列落后方与剧情依据')
        if ('information_control','身份保留') in self.intent_terms and ('information_control','身份揭示') in self.intent_terms:
            self.block.append('同一拍不能既认出身份又保留身份')
        if self.terms and all(d in ('emotion','style','rhythm') or meta['来源']=='偏好' for (d,t),meta in self.terms.items()) and not self.pins:
            self.pending.append('仅有感受或风格节奏，补主目的、动作或关系再决定')
        for first,last in kb.data['边界']['相反变化']:
            if all(('emotional_arc',t) in self.intent_terms for t in (first,last)):
                def roles(word):
                    return {(s.get('主体'),s.get('时点',s.get('阶段'))) for s in self.subjects
                            if s['维度']=='emotional_arc' and s['标准词']==word and isinstance(s.get('主体'),str)
                            and isinstance(s.get('时点',s.get('阶段')),str)}
                message='相反变化须拆开主体或节拍 '+first+' / '+last
                (self.block if roles(first)&roles(last) else self.pending).append(message)
        if ('intention','表现疏离') in self.intent_terms and ('emotional_arc','冷淡到亲近') in self.intent_terms:
            self.pending.append('疏离与靠近方向相反，须核双方主体或先后节拍')
        if not self.terms and not self.pins and not self.unmapped:
            self.pending.append('未给可检索的意图或技术问题')
        for (code,n),edits in list(self.shots.items()):
            local=copy(self)
            local.banned=self.banned.copy()
            local.block=self.block[:]
            local.pending=self.pending[:]
            local.concurrent=self.concurrent.copy()
            for t in edits['禁用']:
                local.ban(t)
            for t in edits['同镜']:
                ident=kb.resolve(t)
                need(kb.cards[ident]['层']=='L1','局部同镜仅接受单项')
                local.concurrent.add(ident)
            local.block.extend('同镜要求使用已禁用的 '+k for k in sorted(local.banned & local.concurrent))
            local.block.extend(kb.collisions(local.concurrent))
            local.conditions=inspect_conditions({'条件':req.get('条件',[])+edits['条件']},self.refs,kb.data['条件'])
            self.shots[code,n]=local

    def read_slots(self,dim,part,location='',scope=None):
        # 排除姓名和判断依据。人物对象的心理、感受和观众反应可分别落在不同维度。
        subject={**(scope or {}),**{k:part[k] for k in ('主体','时点','阶段','依据','性质') if k in part}}
        if isinstance(part.get('人物'),str) and dim!='emotion':
            subject.setdefault('主体',part['人物'])
        for slot,value in part.items():
            if slot in SKIP or slot in ('事项','当事人','时点','阶段','主项','性质','知情人','各方','强度'):
                continue
            if slot=='人物' and dim not in ('emotion','psychology','emotional_arc'):
                continue
            dest=dim
            if dim in ('emotion','psychology'):
                if slot in ('心理','心理状态','psychology'):
                    dest='psychology'
                elif slot in ('情绪','感受','emotion'):
                    dest='emotion'
            via='显式' if slot in ('检索词','策略','主目的') else '取词'
            where=location or slot
            for item in listof(value):
                if slot=='偏好' and isinstance(item,str):
                    word=item.strip()
                    if word:
                        t=self.kb.lookup.get((dest,word))
                        if t:
                            self.add(dest,word,'偏好',quiet=True,slot=where)
                        self.preferred.append(dict(原词=item,采用=[dest+'='+t] if t else [],
                            说明='仅参与排序' if t else '未映射，保留原话由导演比较'))
                    continue
                if isinstance(item,dict):
                    self.read_slots(dest,item,where,subject)
                elif isinstance(item,str) and item.strip() and not (slot=='人物' and dim!='emotion'):
                    self.add(dest,item,via,slot=where)
                    if subject or where in ('人物','观众'):
                        self.subjects.append(dict(维度=dest,原词=item,标准词=self.kb.lookup.get((dest,item)),
                                                  位置=where,**subject))
                elif slot in ('检索词','策略','主目的') and item is not None:
                    need(False,dim+' 的'+slot+'要填非空文本')
        if dim=='emotional_arc' and part.get('起点') and part.get('终点') and not part.get('检索词'):
            joined=str(part['起点'])+'到'+str(part['终点'])
            if (dim,joined) in self.kb.lookup:
                self.add(dim,joined,'起止',slot='起止')
                self.subjects.append(dict(维度=dim,原词=joined,标准词=joined,位置='起止',**subject))

    def ban_effect(self,rule):
        name,sep,value=rule.partition('=')
        dim=LABELS.get(name) if sep else 'information_control'
        t=self.kb.lookup.get((dim,value if sep else name))
        if not t:
            self.pending.append('禁止效果未编码，逐字核对「'+rule+'」')
        else:
            self.effects.add((dim,t))
            if t=='先声后画' and dim in ('intention','information_control'):
                self.effects.update({('intention',t),('information_control',t)})

    def ban(self,x):
        if x in self.kb.names:
            k=self.kb.resolve(x)
            self.banned.add(k)
            self.banned.update(n for n,c in self.kb.cards.items() if c.get('粒度',{}).get('base_id')==k)
        else:
            self.pending.append('尚未编码的禁用项，逐项人工核对原话「'+x+'」')

    def guard(self,rule):
        rule=rule.strip().rstrip('。')
        if re.fullmatch(r'(?:桌侧|本镜|本段|摄影机|机位|相机)?(?:不能退机|不可退机|不许退机|不得退机|无退路|禁止后退|不退机|无法退机|禁止退机)',rule):
            self.banned.update(self.kb.retreat)
        elif re.fullmatch(r'(?:停顿|停手|手停住|递手停住)前不(?:得)?(?:再次)?(?:展示|给出|露出|看见|看清)空(?:座|位)(?:全貌)?',rule):
            self.times.add('延迟揭示')
        elif rule in ('本段保留来者身份','身份保留','不揭示身份','不露身份','不能认出来人'):
            self.add('information_control','身份保留','必守')
        elif rule in ('声源入画之前听不到声音','声源出现前不能出声','禁止先声后画'):
            self.ban_effect('先声后画')
        elif rule.startswith(('禁用','禁止使用')):
            self.ban(rule.split('用',1)[1].strip())
        else:
            self.pending.append('须由导演对照原文「'+rule+'」')

    def information(self,part):
        items=part.get('事项',[])
        need(isinstance(items,list),'信息事项须为数组')
        focus=[x for x in items if isinstance(x,dict) and x.get('主项') is True]
        need(len(focus)<=1,'每节拍至多一个主项')
        for item in items:
            need(isinstance(item,dict),'信息事项须为对象')
            filled(item,'事实','信息事项')
            if '知情' in item:
                need(isinstance(item['知情'],dict) and all(p.strip() and v in ('已知','未知','待核','误判')
                     for p,v in item['知情'].items()),'知情应按人物填已知、未知、待核或误判')
            if '主项' in item:
                need(type(item['主项']) is bool,'主项须为布尔值')
            for prior in self.facts:
                if prior['事实']==item['事实'] and prior.get('时点')==item.get('时点') and prior.get('策略') and item.get('策略'):
                    left,right=(self.kb.lookup.get(('information_control',x['策略']),x['策略']) for x in (prior,item))
                    window={'起幅可见','延迟揭示'}
                    if left!=right and not ((left in window and right in DIRECTIONS) or
                                            (right in window and left in DIRECTIONS)):
                        self.block.append('同一事实在同一时点的策略冲突 '+item['事实'])
            self.facts.append(item)
            if item.get('策略'):
                need(isinstance(item['策略'],str),'策略应为文本')
                main=focus[0] if focus else items[0]
                if (focus and item==main) or not focus and len(items)==1 or (
                        main['事实']==item['事实'] and main.get('时点')==item.get('时点') and
                        main.get('当事人')==item.get('当事人')):
                    self.add('information_control',item['策略'],'事实')
                elif (self.kb.lookup.get(('information_control',item['策略']))=='身份保留' or
                      '身份' in item['事实'] and self.kb.lookup.get(('information_control',item['策略']))=='持续未知'):
                    self.add('information_control','身份保留','事实')
                else:
                    self.pending.append('另守「'+item['事实']+'」的要求「'+item['策略']+'」')
        if not items and '事实' in part:
            filled(part,'事实','信息控制')
            self.facts.append(part)
        if not self.facts and not items and part.get('策略'):
            self.pending.append('无事实支撑的策略仅作检索方向')
        if '揭示时点' in part and re.search('停.*后.*(空位|空座)',str(part['揭示时点'])):
            self.times.add('延迟揭示')
            self.add('information_control','延迟揭示','时点')

    def add(self,d,s,source,quiet=False,slot=''):
        s=s.strip()
        if not s:
            if source in ('显式','事实'):
                raise ValueError('检索词不能为空 '+d)
            return
        tag=self.kb.lookup.get((d,s))
        if tag:
            if slot and slot not in self.context[d,tag]:
                self.context[d,tag].append(slot)
            # 同一词出现在描述、检索词和偏好时，JSON 键顺序不得降低显式要求。
            old=self.terms.get((d,tag),{}).get('来源')
            if old is None or source!='偏好' and (old not in ('显式','事实') or source in ('显式','事实')):
                self.terms[d,tag]=dict(原词=s,匹配='标准' if tag==s else '同义',来源=source,位置=self.context[d,tag])
        elif (d,s) in self.kb.groups:
            self.terms[d,'#'+s]=dict(原词=s,匹配='上位',来源=source)
        elif not quiet:
            candidates=[q+'='+t for (q,x),t in self.kb.lookup.items() if x==s and q!=d]
            note=dict(维度=d,原词=s,来源=source)
            if candidates:
                note['其他维度']=candidates
            self.unmapped.append(note)
            if source in ('显式','事实'):
                self.pending.append('未登记的检索条件 '+d+'='+s)
