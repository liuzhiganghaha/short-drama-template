"""用人工偏色片验证匹配方向、零强度及无音轨输出。"""
from color_match import ff, stats, fit, np, Path, sp, tempfile
import sys
with tempfile.TemporaryDirectory() as folder:
    a,b,c=[Path(folder)/(x+'.mp4') for x in 'abc']
    ff('-f','lavfi','-i','testsrc2=size=320x180:rate=24:duration=2','-c:v','libx264',a)
    ff('-i',a,'-vf','lutyuv=y=val+10:u=val-6:v=val+8','-c:v','libx264',b)
    sp.run([sys.executable,'-B',Path(__file__).with_name('color_match.py'),a,b,
            '--strength','1','--output',c],check=True)
    x,y,z=[stats(f,(0,2)) for f in (a,b,c)]
    g,k=fit(x,y,0)
    assert np.all(g==1) and np.all(k==0)
    def error(v):
        return np.linalg.norm((v-x)[[0,2,3]])
    print('亮度中位数和色度均值的合计偏差',error(y),error(z))
    assert error(z)<error(y)
