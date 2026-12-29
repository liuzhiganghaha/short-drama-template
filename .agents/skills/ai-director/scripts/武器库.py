"""全能导演的可选外部资料入口。独立包没有武器库时仍可读共享专业库。"""
import argparse
import datetime
import json
import os
from pathlib import Path
import subprocess
import sys

SKILL=Path(__file__).resolve().parents[1]
SHARED=SKILL/'shared'
LOCAL=SHARED/'scripts/technique.py'


def locate(path):
    if path:
        return Path(path).expanduser().resolve()
    return next((p/'导演武器库' for p in SKILL.parents if (p/'导演武器库/README.md').is_file()),None)


def trace(args,raw,code,result):
    folder=os.environ.get('AI_DIRECTOR_TRACE')
    if not folder:
        return
    p=Path(folder)
    if not p.is_dir():
        print('未记录，验证目录不存在。',file=sys.stderr)
        return
    log=dict(时间=datetime.datetime.now(datetime.timezone.utc).isoformat(),参数=args,退出码=code)
    if raw:
        try:
            log['检索单']=json.loads(raw)
        except ValueError:
            log['输入']='无法解析'
    try:
        d=json.loads(result)
        log['编号']=d.get('编号')
        log['原文字数']=len(d.get('原文','')+d.get('案例正文',''))
        if '批量展开' in d:
            log['批量展开']=[v['编号'] for v in d['批量展开']]
            log['原文字数']=sum(len(v.get('原文','')+v.get('案例正文','')) for v in d['批量展开'])
        if '创意筛板' in d:
            log['筛板']=[v['用法'] for v in d['创意筛板']]
        log['命中']={k:{t:[x['编号']+'@'+x['用法'] for x in a]
                       for t,a in table.items() if isinstance(a,list)} for k,table in d.get('分层',{}).items()}
    except (ValueError,AttributeError,TypeError,KeyError):
        log['结果长度']=len(result)
    with (p/'武器库调用.jsonl').open('a',encoding='utf-8') as f:
        f.write(json.dumps(log,ensure_ascii=False)+'\n')


def compact(d):
    if '批量展开' in d:
        for item in d['批量展开']:
            compact(item)
        return
    if '首读' in d:
        # 只精简探索，保留每个首读用法的条件，不把待核改成可用。
        selected={v['用法'] for v in d['首读']}
        for table in d['分层'].values():
            for state in list(table):
                table[state]=[v for v in table[state] if v['编号']+'@'+v['用法'] in selected]
                if not table[state]:
                    table.pop(state)
        return
    for table in d.get('分层',{}).values():
        for state,items in table.items():
            if isinstance(items,list):
                table[state]=[{k:v for k,v in row.items() if k in (
                    '编号','用法','做法','得分','冲突','待核','揭示','触发','代价','退出',
                    '状态','现场替换','前提','来源','案例','命中','主目的命中','依赖','直达前提',
                    '辅助辨析','原卡辨析','用法辨析','相斥条件','须明示','替代核对','替代','替代另需',
                    '手段','必要功能','失效','声画','机位核对','替换后不计分')} for row in items]
    if '选定用法' in d and '增补' in d:
        part=d.pop('增补',{})
        if d.get('层')=='L2':
            d['组合判断']={k:part[k] for k in ('定位','判断','保住','组件') if k in part}
        branch=d['选定用法']['键']
        for k in ('适用边界','用法校正'):
            d[k]={branch:d[k][branch]} if branch in d.get(k,{}) else {}
        d.pop('附加用法',None)
    for change in d.get('变化',[]):
        for pos in ('原','现'):
            if change.get(pos):
                change[pos]={k:v for k,v in change[pos].items() if k in ('得分','状态','冲突','待核','主目的命中')}


def open_session():
    """同一次节拍任务共用项目库。缺库、旧版或另指定的外库沿用隔离命令。"""
    root=locate(None)
    if not root or os.environ.get('AI_DIRECTOR_LIBRARY'):
        return None
    where=root/'导演意图索引'
    if not all((where/name).is_file() for name in ('决策索引.json','拍法.py')):
        return None
    for name in ('拍法','拍法库','编目','检索单','填单','通道复核','段内用法'):
        if name in sys.modules and Path(sys.modules[name].__file__).resolve().parent!=where:
            return None
    sys.path.insert(0,str(where))
    try:
        import 拍法
        parser=拍法.make_parser()
        library=拍法.Library()
    except (ImportError,OSError,ValueError,TypeError,KeyError,AttributeError,SyntaxError):
        return None
    finally:
        sys.path.pop(0)

    def call(args,raw):
        # 仅供节拍脚本生成的只读命令使用。失败由旧入口重试并给出原诊断。
        if args[0] not in ('--预检','--查询','--展开','--查词','--统计') or '--重建' in args:
            return None
        flags=[x for x in args if x!='--精简']
        try:
            result=拍法.run(flags,lib=library,stdin=raw,parser=parser)
        except (ValueError,KeyError,OSError,TypeError,AttributeError,ImportError,IndexError,RecursionError,SystemExit):
            return None
        if os.environ.get('AI_DIRECTOR_TRACE'):
            trace(flags,raw,0,json.dumps(result,ensure_ascii=False))
        if '--精简' in args:
            compact(result)
        return result
    return call


def show_slate(data):
    print(data['深度']+'｜'+data['范围'])
    for name in ('冲突','待辨','待导演核对','否定线索','避开依赖'):
        if data[name]:
            print(name+'｜'+'、'.join(v if isinstance(v,str) else json.dumps(v,ensure_ascii=False)
                                    for v in data[name]))
    for idea in data['联想']:
        print('联想｜'+idea['问题'])
    if not data['创意筛板']:
        print('无符合条件的候选')
    for item in data['创意筛板']:
        values=['【'+item['桶']+'】'+item['用法'],'+'.join(item['方向']),item['做法'],
                item['状态']+('·'+item['待核类型'] if item['待核类型'] else '')]
        if item['现场命中']:
            values.append('现场 '+ '、'.join(item['现场命中']))
        notes=[t for t in item['待核'] if t not in data['待导演核对'] and not t.startswith(('仅现场线索','仅全文线索'))]
        if notes:
            values.append('、'.join(notes))
        values.extend(item[k] for k in ('情境提醒','制作提醒','近场','片例') if item.get(k))
        print('｜'.join(values))


def main():
    ap=argparse.ArgumentParser(add_help=False,allow_abbrev=False)
    ap.add_argument('--库',default=os.environ.get('AI_DIRECTOR_LIBRARY'))
    ap.add_argument('--精简',action='store_true')
    ap.add_argument('--灵感','--自由描述',dest='灵感')
    ap.add_argument('--线索',action='append',default=[])
    ap.add_argument('--专业',action='store_true')
    opts,args=ap.parse_known_args()
    if any(a in ('-h','--help','--帮助') for a in args):
        print('日常探索可用 --灵感 “一段原戏” [--线索 已知线索] 或 --查 “目的=引导注意 信息=观众领先”。加 --深度 重点 --精简 看单行筛板。')
    if opts.灵感 is not None or opts.线索:
        from 选法 import opportunities,FEATURES
        unknown=set(opts.线索)-set(FEATURES)
        if unknown:
            ap.error('未识别线索 '+str(sorted(unknown)))
        ideas=opportunities(opts.灵感 or '',opts.线索,slate=any(v.split('=')[0]=='--深度' for v in args))
        args.extend(['--自由描述',opts.灵感 or '', '--联想',json.dumps(ideas,ensure_ascii=False)])
    if opts.专业:
        return subprocess.call([sys.executable,'-B',str(LOCAL),*args])
    root=locate(opts.库)
    where=root/'导演意图索引' if root else None
    if not root or not all((root/name).is_file() for name in ('README.md','导演意图索引/拍法.py','导演意图索引/决策索引.json')):
        print(json.dumps(dict(状态='未接入',说明='本次未查武器库。改用共享专业资料。',
                              专业索引=str(SHARED/'references/索引/入口.md'),专业脚本=str(LOCAL),
                              静态资料=str(where/'三层调用.md') if where and (where/'三层调用.md').is_file() else None),ensure_ascii=False))
        return 3
    if '--重建' in args:
        print('创作入口只读。维护请在库目录运行拍法.py。',file=sys.stderr)
        return 2
    raw=sys.stdin.read() if not args or '-' in args else None
    p=subprocess.run([sys.executable,'-B',str(where/'拍法.py'),*args],input=raw,text=True,
                     capture_output=True,encoding='utf-8')
    if os.environ.get('AI_DIRECTOR_TRACE') and '--查询' in args and raw is None:
        try:
            raw=Path(args[args.index('--查询')+1]).read_text(encoding='utf-8')
        except (IndexError,OSError):
            pass
    trace(args,raw,p.returncode,p.stdout)
    if p.returncode:
        print(p.stderr.rstrip(),file=sys.stderr)
        print('未取得结果。核对输入，或读 '+str(where/'三层调用.md')+' 及共享专业资料。',file=sys.stderr)
        return p.returncode
    if opts.精简 and not set(args).intersection({"-h","--help","--帮助"}):
        d=json.loads(p.stdout)
        if '创意筛板' in d:
            show_slate(d)
            return 0
        compact(d)
        print(json.dumps(d,ensure_ascii=False))
    else:
        print(p.stdout,end='')
    return 0


if __name__=='__main__':
    sys.exit(main())
