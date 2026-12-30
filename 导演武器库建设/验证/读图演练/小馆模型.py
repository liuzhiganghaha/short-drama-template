"""Blender 4.5，米制的虚拟场地。输出三张自制静帧，不读取外部照片，不代表实际勘察。"""
from pathlib import Path
from math import pi, sin, cos
import json
import sys

import bpy
from mathutils import Vector

if not bpy.app.background:
    raise RuntimeError('限后台全新进程运行，不覆盖当前场景。')
root=Path(sys.argv[sys.argv.index('--')+1]).resolve()
root.mkdir(parents=True,exist_ok=True)
if any(root.iterdir()):
    raise ValueError('另选空目录保存本轮样张，不覆盖以前的图。')
bpy.ops.wm.read_factory_settings(use_empty=True)
scene=bpy.context.scene
scene.render.engine='CYCLES'
scene.cycles.device='CPU'
scene.cycles.samples=20
scene.cycles.use_denoising=True
scene.cycles.max_bounces=5
scene.cycles.diffuse_bounces=3
scene.cycles.glossy_bounces=2
scene.cycles.seed=34
scene.render.resolution_x=1152
scene.render.resolution_y=720
scene.render.resolution_percentage=100
scene.render.film_transparent=False
scene.render.image_settings.file_format='PNG'
scene.render.image_settings.color_mode='RGB'
scene.unit_settings.system='METRIC'
scene.world=bpy.data.worlds.new('午后天光')
scene.world.use_nodes=True
scene.world.node_tree.nodes.get('Background').inputs[0].default_value=(.40,.56,.76,1)
scene.world.node_tree.nodes.get('Background').inputs[1].default_value=.32
scene.view_settings.view_transform='AgX'
scene.view_settings.exposure=.4


def paint(name,hexcode,rough=.5,metal=0.,light=0.):
    mat=bpy.data.materials.new(name)
    mat.use_nodes=True
    bs=mat.node_tree.nodes.get('Principled BSDF')
    col=tuple((int(hexcode[i:i+2],16)/255)**2.2 for i in (0,2,4))+(1.,)
    bs.inputs['Base Color'].default_value=col
    bs.inputs['Roughness'].default_value=rough
    bs.inputs['Metallic'].default_value=metal
    if light:
        bs.inputs['Emission Color'].default_value=col
        bs.inputs['Emission Strength'].default_value=light
    return mat


plaster=paint('米色墙','efe1c8')
wood=paint('水曲柳','bf8853',.36)
dark=paint('胡桃木','623e30')
edge=paint('墨青','19484b',.35)
band=paint('灰蓝','6e9997')
red=paint('朱砂','c44125',.3)
gold=paint('黄铜','aa7036',.3,.45)
white=paint('白釉','fcf1d9',.21)
ink=paint('铸铁','29393e',.42,.45)
blue=paint('藏青','1b425f')
joint=paint('填缝','515962')
tiles=[paint('方砖'+str(i),c,.55) for i,c in enumerate(('929c9d','97a5a6','879799','8e9d9e'))]
sun=paint('午后窗','ffeaba',.5,0,4)
mark=paint('黄线','ffbf00',.44,0,.28)
leaf=paint('叶','286449')
bright=paint('浅叶','72a164')
cream=paint('浅棉','f1d8a8')
cart=paint('珊瑚红','c83924',.27)
grey=paint('银灰','bdc5bf',.27,.66)
rubber=paint('轮胎','142028')
shadow=paint('门洞','172f37')


def finish(obj,tag,mat,bevel=0.):
    obj.name=tag
    obj.data.materials.append(mat)
    if bevel:
        m=obj.modifiers.new('倒角','BEVEL')
        m.width=bevel
        m.segments=3
        m.harden_normals=True
    return obj


def box(tag,xyz,dims,mat,b=.003):
    bpy.ops.mesh.primitive_cube_add(size=1,location=xyz)
    obj=bpy.context.object
    obj.dimensions=dims
    bpy.ops.object.transform_apply(location=False,rotation=False,scale=True)
    return finish(obj,tag,mat,b)


def tube(tag,xyz,r,h,mat,axis='z',b=.002,r2=None):
    bpy.ops.mesh.primitive_cone_add(vertices=48,radius1=r,radius2=r if r2 is None else r2,depth=h,location=xyz,
          rotation={'z':(0,0,0),'x':(0,pi/2,0),'y':(pi/2,0,0)}[axis])
    return finish(bpy.context.object,tag,mat,b)


def ball(tag,xyz,scale,mat):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=32,ring_count=16,location=xyz)
    obj=bpy.context.object
    obj.scale=scale
    for p in obj.data.polygons:
        p.use_smooth=True
    return finish(obj,tag,mat)


def area(tag,location,target,w,energy,color):
    light=bpy.data.lights.new(tag,'AREA')
    light.energy=energy
    light.shape='DISK'
    light.size=w
    light.color=color
    obj=bpy.data.objects.new(tag,light)
    scene.collection.objects.link(obj)
    obj.location=location
    obj.rotation_euler=(Vector(target)-obj.location).to_track_quat('-Z','Y').to_euler()


def camera(loc,target,focal):
    cam=bpy.data.cameras.new('勘景定焦')
    cam.lens=focal
    cam.sensor_width=36
    obj=bpy.data.objects.new('勘景视点',cam)
    scene.collection.objects.link(obj)
    obj.location=loc
    obj.rotation_euler=(Vector(target)-obj.location).to_track_quat('-Z','Y').to_euler()
    return obj


def chair(cx,material):
    cy=2.43
    for x in [cx-.195,cx+.195]:
        for y,h in [(cy-.18,.47),(cy+.18,.92)]:
            box('椅腿',(x,y,h/2),(.038,.042,h),material,.009)
    box('坐面',(cx,cy,.448),(.48,.46,.048),material,.019)
    box('椅背',(cx,cy+.177,.923),(.50,.048,.157),material,.023)
    for x in [cx-.095,cx,cx+.095]:
        box('背档',(x,cy+.18,.66),(.022,.029,.4),material,.007)
    box('横档',(cx,cy+.18,.212),(.40,.025,.034),material,.006)


def bowl(x,y):
    tube('碗足',(x,y,.764),.046,.014,white)
    tube('碗',(x,y,.805),.045,.076,white,r2=.091)
    tube('碗内蓝纹',(x,y,.843),.085,.002,blue,b=0)
    tube('米饭',(x,y,.845),.081,.003,cream,b=0)
    ball('米饭',(x,y,.845),(.080,.080,.015),white)


def plant(x,y,z):
    tube('陶盆',(x,y,z+.065),.062,.13,red,r2=.10)
    tube('泥土',(x,y,z+.132),.095,.01,dark)
    for j in range(12):
        a=j*pi/6
        r=.065+.039*(j%3)
        p=ball('叶片',(x+r*cos(a),y+r*sin(a),z+.196+.035*(j%4)),(.038,.018,.099),bright if j%4==0 else leaf)
        p.rotation_euler=(0,.48+.17*(j%5),a)


box('地面',(0,.25,-.075),(6,7.5,.12),joint,0)
for i in range(-6,6):
    for j in range(-7,8):
        box('五十厘米砖',(.5*i+.25,.5*j+.25,-.01),(.494,.494,.02),tiles[(i*3+j*5+i*j)%4],.002)
for side in [-1,1]:
    at=-3.35 if side==-1 else 3.48
    box('墙面',(0,at,1.7),(6,.10,3.4),plaster)
    box('护墙板',(0,at-side*.065,.62),(6,.04,1.24),edge)
    box('压顶木',(0,at-side*.09,1.233),(6,.05,.046),wood)
    box('踢脚',(0,at-side*.085,.064),(6,.055,.128),dark)
    for j in range(-19,20):
        box('竖线',(j*.15,at-side*.09,.655),(.015,.013,1.06),band)
    x=side*2.89
    box('侧墙',(x,.1,1.7),(.11,7.2,3.4),plaster)
    box('墙裙',(x-side*.067,.1,.62),(.052,7.2,1.24),edge)
box('顶棚',(0,.1,3.41),(6,7,.06),plaster)
for x in (-1.65,-1.26,-.87,-.48,-.09):
    for z in (1.59,2.07):
        box('窗',(x,3.408,z),(.356,.038,.441),sun,.001)
box('窗台',(-.88,3.28,1.31),(2.1,.31,.066),wood)
plant(-.11,3.23,1.343)
box('画框',(.86,3.40,1.825),(.74,.046,.90),dark,.016)
box('画纸',(.86,3.371,1.825),(.68,.02,.85),cream)
tube('太阳',(.94,3.352,1.942),.181,.01,red,'y')
for i,c in enumerate((edge,band,edge)):
    box('水纹',(.865,3.337,1.549+i*.075),(.52,.011,.05),c)
for x in (-.54,.54):
    for y in (1.49,1.99):
        box('桌腿',(x,y,.36),(.058,.058,.72),dark,.007)
box('桌边',(0,1.74,.668),(1.26,.622,.095),wood,.011)
box('桌面',(0,1.74,.73),(1.43,.73,.054),wood,.017)
chair(-.452,blue)
chair(.452,red)
for x in (-.41,.41):
    box('餐垫',(x,1.81,.759),(.36,.35,.004),cream,.001)
    bowl(x,1.80)
    for y in [1.682,1.704]:
        tube('筷',(x,y,.77),.004,.236,dark,'x',.001)
tube('小壶',(0,1.97,.84),.063,.166,white,r2=.047)
tube('壶盖',(0,1.97,.935),.047,.024,edge)
for x in [-.097,.097]:
    tube('杯',(x,1.946,.796),.033,.075,white,r2=.04)
    tube('茶',(x,1.946,.834),.035,.003,dark)
for x in [-1.8,1.8]:
    tube('灯线',(x,1.4,2.87),.008,1.06,ink)
    tube('灯罩',(x,1.4,2.29),.24,.24,gold,r2=.075)
    ball('灯芯',(x,1.40,2.17),(.068,.068,.053),sun)
area('窗光',(-1.28,2.96,2.54),(.35,1.48,.5),1.46,245,(1.,.82,.60))
area('天花散射',(.7,.15,3.12),(-.3,1.6,.35),2.55,175,(1.,.87,.73))
area('后门',(-1.46,-2.23,2.9),(.2,-.62,.38),1.75,245,(.82,.93,1.))
area('侧光',(2.45,-.33,2.48),(.5,-1.5,.45),1.28,150,(1.,.81,.5))

# 机后范围。刻度为真实几何，连续两道黄线的内侧相距 1 米。
for s in [-1,1]:
    box('边线',(s*.5125,-1.,.003),(.025,2.035,.004),mark,0)
    for j in range(5):
        box('五十厘米刻度',(s*.588,-.5*j,.004),(.17,.037,.004),mark,.001)
for x,y in [(.28,.038),(.038,.28)]:
    box('甲点',(0,0,.005),(x,y,.004),mark,0)
box('餐边柜',(-1.53,-1.97,.48),(.66,2.0,.96),edge,.028)
box('柜面',(-1.53,-1.97,.976),(.73,2.06,.072),wood,.011)
for j in range(5):
    box('柜门',(-1.525+.34,-2.72+.376*j,.49),(.02,.345,.793),band,.011)
    tube('拉手',(-1.158,-2.72+.376*j,.717),.024,.052,gold,'x')
plant(-1.53,-1.34,1.018)
for i in range(6):
    tube('餐盘',(-1.54,-1.81,1.03+i*.021),.144,.022,white)
box('后门',(.17,-3.22,1.1),(1.16,.09,2.2),dark)
box('门内',(.17,-3.16,1.1),(1.04,.055,2.1),band)
box('铜板',(.17,-3.11,.32),(.91,.028,.318),gold)
box('窗影',(.17,-3.11,1.62),(.83,.028,.68),shadow)
tube('门把',(-.21,-3.08,1.1),.041,.082,gold,'y')
for x in [1.5,2.19]:
    box('长凳座',(x,-1.97,.455),(.68,2.27,.12),wood,.029)
    for y in [-2.83,-1.1]:
        box('凳腿',(x,y,.205),(.22,.11,.41),dark,.01)
box('软靠',(2.46,-1.97,.826),(.15,2.24,.68),edge,.04)
front=camera((0,0,1.295),(0,2.2,.985),30.)
rear=camera((0,1.135,1.852),(0,-.80,.18),24.)
# 在送读前验证车体扫过的四角。以画框左下为 (0,0)，这里只能验证投影在画内。
from bpy_extras.object_utils import world_to_camera_view
bpy.context.view_layer.update()
coverage=[]
for x in [-.3,.3]:
    for y in [.2,-1.70]:
        pixel=world_to_camera_view(scene,rear,Vector((x,y,0.)))
        assert .01<pixel.x<.99 and .01<pixel.y<.99 and pixel.z>0, (x,y,pixel)
        coverage.append(dict(地面=[x,y],归一画幅=[pixel.x,pixel.y]))

records={}
def render(name,cam,blocker):
    file=root/(name+'.png')
    scene.camera=cam
    scene.render.filepath=str(file)
    bpy.ops.render.render(write_still=True)
    records[name]=dict(位置=list(cam.location),欧拉角=list(cam.rotation_euler),焦距毫米=cam.data.lens,
                       画幅毫米=cam.data.sensor_width,餐车入场=blocker)
render('甲一',front,False)
render('甲二',rear,False)
# 仅改动走廊内的餐车。最外缘 x 为正负 0.685，面板横跨两条黄色边线。
for z in [.181,.872]:
    box('车台',(0,-.98,z),(1.37,.627,.063),cart,.026)
    box('车盘',(0,-.98,z+.031),(1.289,.54,.021),dark,.013)
for x in [-.618,.618]:
    for y in [-1.22,-.74]:
        tube('立柱',(x,y,.57),.021,.84,grey)
        tube('轮轴',(x,y,.092),.023,.141,grey)
        tube('轮子',(x,y,.074),.074,.047,rubber,'x')
    tube('把手',(x,-.98,.986),.024,.519,grey,'y')
box('前面板',(0,-.723,.616),(1.235,.033,.444),cart,.028)
box('前镶边',(0,-.703,.62),(1.107,.018,.029),cream)
for j in range(4):
    tube('车上盘',(-.29,-.995,.931+j*.025),.17,.027,white)
tube('保温瓶',(.214,-.975,1.066),.092,.33,edge)
tube('瓶盖',(.214,-.975,1.256),.071,.065,grey)
render('甲三',rear,True)
(root/'几何.json').write_text(json.dumps(dict(性质='人工搭建的虚拟场地，非实景、非现场许可。单位米。',
    渲染器=bpy.app.version_string,地砖边长=.5,甲点=[0,0],边线内缘=[-.5,.5],路线末端=[0,-2],
    需走距离=1.5,机体宽深=[.6,.4],餐车占地=[-.685,.685,-1.2935,-.6665],相机=records,反向图地面四角投影=coverage),ensure_ascii=False,indent=2)+'\n')

