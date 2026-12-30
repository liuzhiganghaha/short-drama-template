"""对照独立初测运行接口逆查，并以明确的逐拍初看结果挑战同一份提前泄露稿。"""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
ORIGIN=HERE/'独立复核/接口逆查'


def replay():
    base=json.loads((ORIGIN/'初测.json').read_text(encoding='utf8'))
    proc=subprocess.run([sys.executable,'-B',str(ORIGIN/'逆查.py'),'--库','导演武器库'],cwd=ROOT,
                        check=True,text=True,capture_output=True)
    got=json.loads(proc.stdout)
    assert len(got['用例'])==len(base['用例'])==20
    assert got['调用次数']==base['调用次数']==36 and got['输入表']==base['输入表']
    for row,old in zip(got['用例'],base['用例']):
        assert all(row[k]==old[k] for k in ['编号','项目','期望'])
        for call,source in zip(row['调用'],old['调用'],strict=True):
            assert call['参数']==source['参数'] and call.get('标准输入')==source.get('标准输入')
        if row['编号']!='逆20':
            assert row['结论']=='符合',row
        row['初测结论']=old['结论']
    call=got['用例'][-1]['调用'][0]
    scene=got['输入表'][call['标准输入']]
    choice=deepcopy(got['输入表'][call['参数'][-1]])
    proof=[]
    with TemporaryDirectory() as tmp:
        p=Path(tmp)/'采用.json'
        def check(status):
            p.write_text(json.dumps(choice,ensure_ascii=False),encoding='utf8')
            run=subprocess.run([sys.executable,'-B','.agents/skills/ai-director/scripts/武器库.py',
                                '--查询','-','--核对采用',str(p)],input=json.dumps(scene,ensure_ascii=False),
                                capture_output=True,cwd=ROOT,text=True)
            record=dict(核查=status,退出码=run.returncode)
            proof.append(record)
            if run.returncode:
                assert run.returncode==2 and '提前可辨' in run.stderr and '等待' in run.stderr,run.stderr
                record['首次可辨不符']=json.loads(run.stderr.splitlines()[0])
                return
            out=json.loads(run.stdout)
            record.update(首见复核=out['首见复核'],待导演核对=out['待导演核对'])
            return out
        head=check('原稿仅核引用')['首见复核'][0]
        assert '未逐拍' in head['逐拍记录']
        lines=head['早于所引原句']
        assert [row['节拍'] for row in lines]==['第一盒','离开','等待','重见']
        assert lines[2]['原句'].startswith('从镜子里已能看到')
        notes=[('未发生','小岚亲手接到第一盒。'),('只有线索','知道小岚出画，座位还未见全。'),
               ('待核','核第三拍的镜面。'),('只有线索','本拍引文之前只说切回。')]
        rows=[dict(line,状态=status,说明=why) for line,(status,why) in zip(lines,notes,strict=True)]
        choice['信息核对'][0]['此前逐拍']=rows
        assert check('明确镜面待核')['核对结果']=='须导演核实'
        rows[2].update(状态='已可辨',说明='镜中椅子已空，观众在切回之前就能认出。')
        assert check('按初看登记提前可辨') is None
    got['逐拍增验']=dict(三次调用=proof,最后一次采用单=choice,
                          局限='逆20 仍为文字理解边界。新增三次调用只核明示的逐拍判断，不能代替人看倒影或听声音。')
    return got


if __name__=='__main__':
    print(json.dumps(replay(),ensure_ascii=False,indent=2))
