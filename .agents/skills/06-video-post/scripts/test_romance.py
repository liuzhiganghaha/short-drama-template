import numpy as np
from romance import grade, LOOKS
x=np.random.default_rng(34).integers(0,256,(90,160,3),dtype=np.uint8)
for name in LOOKS:
    y=grade(x,name)
    assert y.shape==x.shape and y.dtype==x.dtype and not np.array_equal(y,x)
    assert np.array_equal(x,grade(x,name,0))
    assert np.array_equal(y,grade(x,name))
    assert np.array_equal(x,grade(x,name,protect=np.ones(x.shape[:2])))
    assert np.array_equal(grade(x,name,bloom=0),grade(x,name,light_mask=np.zeros(x.shape[:2])))
base=grade(x,'都市夜色')
assert np.array_equal(grade(x,'都市夜色',contrast=0,vignette=0),base)
assert not np.array_equal(grade(x,'都市夜色',contrast=.2),base)
v=grade(x,'都市夜色',vignette=.4)
assert v[0,0].mean()<base[0,0].mean() and v[45,80].mean()>v[0,0].mean()
for kw in ({'contrast':.5},{'vignette':.8},{'vignette':-.1}):
    try:
        grade(x,'都市夜色',**kw); raise AssertionError('应报错')
    except ValueError:
        pass
print('八组预设通过输出、零强度、可复现性、保护区和局部柔光测试；对比与暗角通过默认、数值与范围测试')
