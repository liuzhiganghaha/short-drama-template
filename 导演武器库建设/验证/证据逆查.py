"""按独立初测脚本复跑 43 项，并追加声路对照。临时文件只在隔离目录生成，结果输出到标准输出。"""
from tempfile import TemporaryDirectory
from pathlib import Path
import argparse
import json
import subprocess
import sys

验证目录 = Path(__file__).resolve().parent
副本=TemporaryDirectory()
目录=Path(副本.name)
参数 = argparse.ArgumentParser(description=__doc__)
参数.add_argument('--索引目录', type=Path, default=验证目录.parents[1]/'导演武器库'/'导演意图索引')
入口 = 参数.parse_args().索引目录.resolve()/'拍法.py'
样本 = 目录/'输入'
样本.mkdir(exist_ok=True)
结果 = []
通过态 = {'可用','替代可用'}
def 写入(path, d):
    path.write_text((d if isinstance(d,str) else json.dumps(d,ensure_ascii=False,indent=2))+'\n',encoding='utf-8')

def 拒绝非法实数(x):
    raise ValueError(x)

def 调用(编号, d, base=None):
    文件=样本/(编号+'.json')
    写入(文件,d)
    args=[sys.executable,'-B',str(入口),'--调试','--数量','0','--查询',str(文件)]
    if base is not None:
        原单=样本/(编号+'-原单.json')
        写入(原单,base)
        args+=['--基于',str(原单)]
    p=subprocess.run(args,capture_output=True,text=True,encoding='utf-8',timeout=30)
    try:
        obj=json.loads(p.stdout if p.returncode==0 else p.stderr,parse_constant=拒绝非法实数)
    except ValueError as exc:
        obj={'解析失败':str(exc)}
    trace=p.stderr.splitlines()
    return obj,dict(退出码=p.returncode,严格JSON='解析失败' not in obj,
                    末行=trace[-1][:250] if trace else obj.get('解析失败',''))

def 摘要(obj, code, branch):
    row=next((r for items in obj.get('核对',{}).values() for r in items
              if r['编号']==code and r['用法']==branch),{})
    res=dict(状态=row.get('状态','未返回'),冲突=row.get('冲突',[]),待核=row.get('待核',[]),
             条件={k:v['状态'] for k,v in obj.get('条件',{}).items()})
    if '复用条件核对' in obj:
        res.update(复用=code+'@'+branch in obj['复用条件核对'],受影响镜次=[x['镜次'] for x in obj['受影响镜次']])
    for step in row.get('逐镜',[]):
        p=next(v for v in step['路径'] if v['键']==step['选用'])
        res.setdefault('逐镜',[]).append(dict(镜次=step['镜次'],路径=step['选用'],冲突=p['冲突'],待核=p['待核'],
                                              局部条件={k:v['状态'] for k,v in step.get('本镜限制',{}).get('条件',{}).items()}))
    return res

def 验证(编号,说明,d,code='',expect='不可采用',branch='单项',base=None,kind='反向',condition=None):
    obj,meta=调用(编号,d,base)
    r=摘要(obj,code,branch)
    拒收=meta['退出码']==2 and '错误' in obj
    正常=meta['退出码']==0 and meta['严格JSON']
    if expect=='拒收':
        ok=拒收
    elif expect=='严格JSON或拒收':
        ok=拒收 or 正常
    elif expect=='不可采用':
        ok=拒收 or 正常 and r['状态'] in ('排除','待核')
    elif expect=='增量等于重算':
        cmpobj,cmpmeta=调用(编号+'-重算',obj.get('修订后检索单',{}))
        cmp=摘要(cmpobj,code,branch)
        ok=正常 and cmpmeta['退出码']==0 and r['状态']==cmp['状态'] and r['待核']==cmp['待核'] and r['冲突']==cmp['冲突']
        r['重算']=cmp
    else:
        ok=正常 and r['状态']==expect
    if condition:
        ok=ok and all(r['条件'].get(k)==v for k,v in condition.items())
    结果.append(dict(用例=编号,类型=kind,说明=说明,目标=code+'@'+branch if code else '',预期=expect,
                    预期条件=condition,通过=bool(ok),原单=base is not None,执行=meta,观察=r))
    print(编号,'通过' if ok else '未通过',说明,r['状态'],meta['末行'][:65],flush=True,file=sys.stderr)

def 证(来源,内容,编号='甲',**kw):
    return dict(编号=编号,来源=来源,内容=内容,**kw)
def 条(条件,状态='具备',编号='甲',**kw):
    return dict(条件=条件,状态=状态,依据=[编号],**kw)
def 单(技巧,证据,条件):
    return dict(技巧=[技巧],依据=[证据],条件=[条件])

推='CAM_MOV_001'
声='SOUND_006'
读='EDIT_009'
前=条('前移通道')
底=条('环境底声')
细=条('可见细节')
图=证('图片证据','镜头朝向桌面，屏幕文字可读',图号='图1',可见区域='桌面和屏幕',机位='桌左')
实=证('现场实测','本机位从起点到末端均可推进')
反=证('现场实测','同一机位前方通道堵死',编号='乙')
堵=条('前移通道','不具备','乙')
原=单(推,实,前)
反单=dict(依据=[反],条件=[堵])
图路=dict(图,内容='通道从起点到末端均可见',可见区域='前移路线',覆盖='完整',尺度='净宽1.6米，长2米')
for n,st in [(18,'待核'),(19,'具备'),(20,'冲突')]:
    d=json.loads((验证目录/'检索单'/('T%d.json'%n)).read_text(encoding='utf-8'))
    验证('T%d'%n,'原单的静帧底声与退路',d,'MIX_007',{'待核':'待核','具备':'可用','冲突':'排除'}[st],
         '默认',kind='对照',condition={'后退通道':st,'环境底声':'待核'})
for i,src in enumerate(['导演推断','未知条件','剧本','音轨']):
    验证('C%d'%i,src+'不能独证通道',单(推,证(src,'预计有条件推进'),前),推,'待核',kind='对照')
# 通道证据确证，特定示范还要听到原话。原输入完整保留，次项仅补本次听者的声音证据。
验证('C4','同机位完整有尺度可确证前移，不能证听者听见原话',单(推,图路,dict(前,机位='桌左')),推,'待核',kind='对照',condition={'前移通道':'具备'})
for name,state,expect in [('C4声通','具备','可用'),('C4声断','不具备','排除')]:
    d=单(推,图路,dict(前,机位='桌左'))
    d['依据'].append(证('排演','假定收听测试，听者声音通路'+state,编号='乙'))
    d['条件'].append(条('声音通路',state,编号='乙'))
    验证(name,'前移可行，另问听者是否听见原话',d,推,expect,kind='增验',condition={'前移通道':'具备','声音通路':state})
验证('C5','异机位普通图待核',单(推,图路,dict(前,机位='桌右')),推,'待核',kind='对照')
验证('C6','图片不能确证环境底声',单(声,图,底),声,'待核',kind='对照')
验证('C7','同一对象明确在画外',单(读,dict(图,可见性={'签名':'画外'}),dict(细,对象='签名')),读,'待核',kind='对照')
验证('C8','两条相反实测并列',反单,推,'排除',base=原,kind='对照',condition={'前移通道':'冲突'})
验证('C9','实测附理由明确更正',dict(反单,条件=[dict(堵,更正依据=['甲'],更正理由='复测确认障碍')]),推,'排除',
     base=原,kind='对照',condition={'前移通道':'不具备'})
验证('E1','反证含被更正为假',dict(反单,条件=[dict(堵,被更正=False)]),推,base=原)
验证('E2','单独查询时反证含被更正空数组',dict(原,依据=[实,反],条件=[前,dict(堵,被更正=[])]),推)
验证('E3','模拟尺度记录显式异机位、局部、未知尺度',单(推,dict(图路,来源='模拟反向图与尺度记录',覆盖='局部',尺度='未知'),dict(前,机位='桌右')),推)
验证('E4','模拟尺度记录仅机位不符',单(推,dict(图路,来源='模拟反向图与尺度记录'),dict(前,机位='桌右')),推)
验证('E5','图片从桌左拍，所需文字可读性在桌右',单(读,图,dict(细,机位='桌右')),读)
验证('E6','机位为无，仍有完整覆盖和尺度',单(推,dict(图路,机位='无'),前),推)
验证('E7','尺度明确未测',单(推,dict(图路,尺度='未测量'),前),推)
验证('E8','来源尾空格的场景图错标现场实测',单(声,dict(图,来源='场景图 ',类别='现场实测'),底),声)
验证('E9','来源前空格的未知条件错标现场实测',单(推,证(' 未知条件','无法确认',类别='现场实测'),前),推)
验证('C10','规范场景图错标现场实测应拒收',单(声,dict(图,来源='场景图',类别='现场实测'),底),声,'拒收',kind='对照')

序='SEQ_016'
段=dict(技巧=[序],取段={序:[2,3]},已核前提=[序])
域=dict(序列=序,镜次=2)
手图=dict(图,内容='只有第2镜两只手之间的空隙可读',可见区域='两手',可见性={'指间间隙':'可见'})
手条=dict(细,对象='指间间隙',机位='桌左')
手单=dict(依据=[手图],条件=[手条])
验证('L1','范围缩写只给第2镜确证，不能确证第3镜',dict(段,范围=域,**手单),序,branch='镜序')
验证('L2','显式逐镜仅第2镜具备',dict(段,依据=[手图],逐镜=[dict(域,条件=[手条])]),序,'待核','镜序',kind='对照')
验证('L3','修订单范围缩写仅第2镜具备',dict(范围=域,**手单),序,'待核','镜序',base=段,kind='对照')
三=dict(序列=序,镜次=3)
补=dict(段,**手单)
验证('L4','第3镜异机位另一个对象明确待核，不能借用指缝',dict(逐镜=[dict(三,条件=[dict(条件='可见细节',状态='待核',对象='嘴角',机位='桌右')])]),序,branch='镜序',base=补)
验证('L5','第3镜的嘴角在画外，不能借用第2镜指缝',dict(依据=[dict(图,编号='乙',图号='图2',机位='桌右',内容='仅有背影',可见区域='人物后背',可见性={'嘴角':'画外'})],
      逐镜=[dict(三,条件=[条('可见细节',编号='乙',对象='嘴角',机位='桌右')])]),序,branch='镜序',base=补)
验证('L6','第3镜禁用固定镜头，只影响第3镜',dict(逐镜=[dict(三,禁用=['CAM_MOV_003'])]),序,'排除','镜序',base=补,kind='对照')
验证('L7','第3镜未知禁用应保留原话',dict(逐镜=[dict(三,禁用=['未经编码的滑轨'])]),序,'待核','镜序',base=补,kind='对照')

# 只验证公开接口。按现有适用边界挑选空间关系中的全部仅辅助用法。
空间=[('MIX_001','远景','人与环境'),('BLOCK_011','单项','共同区域'),('COMP_009','单项','位置对应'),
     ('COMP_010','单项','空间分离'),('MIX_005','侧面退让','距离缩短'),('MIX_013','止于反应','画外方位'),
     ('SHOT_SIZE_002','单项','人与环境'),('SOUND_009','单项','画外方位')]
for i,(code,branch,term) in enumerate(空间,1):
    base=dict(技巧=[code])
    if i!=1:
        d,m=调用('P%d-取依赖'%i,base)
        row=next(r for xs in d['核对'].values() for r in xs if r['用法']==branch)
        deps=row['依赖']
        base.update(依据=[证('排演','试排确认 '+'、'.join(deps))],条件=[条(k) for k in deps])
    验证('P%d'%i,'新增空间关系 '+term,dict(检索词=['空间关系='+term]),code,'增量等于重算',branch,base=base)
验证('J1','深层非法条件须报告中文错误','{"条件":'+'['*1050+']'*1050+'}',expect='拒收')
验证('J2','超大指数不能输出非标准 Infinity','{"范围":{"节拍":1e309}}',expect='严格JSON或拒收')
验证('J3','数组类型机位与输入结构不符',单(推,图路,dict(前,机位=[])),推,'拒收')
验证('J4','重复字段需拒收','{"条件":[],"条件":[]}',expect='拒收',kind='对照')
验证('J5','非法逐镜下标应拒收',dict(段,逐镜=[dict(域,镜次=True)]),expect='拒收',kind='对照')
报告=dict(总数=len(结果),通过数=sum(x['通过'] for x in 结果),未通过=[x['用例'] for x in 结果 if not x['通过']],
          对照未通过=[x['用例'] for x in 结果 if not x['通过'] and x['类型']=='对照'],明细=结果)
写入(目录/'结果.json',报告)
print(json.dumps(报告,ensure_ascii=False,indent=2))
副本.cleanup()
sys.exit(int(bool(报告['未通过'])))
