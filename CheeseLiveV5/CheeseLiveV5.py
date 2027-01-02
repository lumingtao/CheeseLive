import os
# Fusion API uses cm. All placements use the native component frame.
import math, random, traceback
import adsk.core as C
import adsk.fusion as F

from .layout import prepare,generate,tool,probes,adapt

def boundary(face,selected,bridge):
    points=[]
    tangent=list(face.tangentiallyConnectedFaces) if bridge else []
    for edge in face.edges:
        if any(f!=face and f in selected and f in tangent for f in edge.faces):
            continue
        ev=edge.evaluator
        ok,a,b=ev.getParameterExtents()
        if not ok: raise ValueError('边界参数读取失败')
        ok,path=ev.getStrokes(a,b,0.005)
        if not ok or len(path)<2: raise ValueError('边缘采样失败')
        for p,q in zip(path,path[1:]):
            n=max(1,math.ceil(p.distanceTo(q)/0.075))
            points.extend((p.x+(q.x-p.x)*i/n,p.y+(q.y-p.y)*i/n,p.z+(q.z-p.z)*i/n) for i in range(n+1))
    return points


TITLE='奶酪纹理 V5.3.3'
ID='CheeseLiveV5_79b6e827'
PANEL='SolidCreatePanel'
permanent=[]
session=[]
cache=[]

def surface(face,index):
    rng=random.Random(19057+index)
    cyl=C.Cylinder.cast(face.geometry)
    if not cyl and not C.Plane.cast(face.geometry):
        raise ValueError('仅支持平面和凸圆柱面。请跳过顶部细圆角、球面或自由曲面。')
    ev=face.evaluator
    box=ev.parametricRange()
    a,b=box.minPoint,box.maxPoint
    pool=[]
    for _ in range(min(1800,max(420,int(face.area*55)))):
        uv=C.Point2D.create(rng.uniform(a.x,b.x),rng.uniform(a.y,b.y))
        if not ev.isParameterOnFace(uv): continue
        ok,p=ev.getPointAtParameter(uv)
        if not ok: continue
        ok,v=ev.getNormalAtParameter(uv)
        if not ok or not v.normalize(): continue
        if cyl and cyl.origin.vectorTo(p).dotProduct(v)<=0:
            raise ValueError('选到了凹圆柱面，请只选外侧凸圆角。')
        pool.append(((p.x,p.y,p.z),(v.x,v.y,v.z)))
    if not pool: raise ValueError('没有采到面内点，请改选较大的外表面。')
    return pool

def point(p,v,t):
    return C.Point3D.create(*(x-u*t for x,u in zip(p,v)))

def wall(body,p,v):
    # Start 0.02 mm inside. Ignore hits on other solids.
    start=point(p,v,.002)
    inside=F.PointContainment.PointInsidePointContainment
    if body.pointContainment(start)!=inside: return None
    hits=C.ObjectCollection.create()
    faces=body.parentComponent.findBRepUsingRay(start,C.Vector3D.create(*[-u for u in v]),
        F.BRepEntityTypes.BRepFaceEntityType,-1,False,hits)
    for i in range(faces.count):
        if faces.item(i).body!=body: continue
        t=start.distanceTo(hits.item(i))+.002
        if t<.003: continue
        if body.pointContainment(point(p,v,t+.003))!=F.PointContainment.PointOutsidePointContainment: return None
        return t
    return None

def cut(body,holes,through,limit):
    manager=F.TemporaryBRepManager.get()
    out=manager.copy(body)
    accepted=[]
    big=0
    thin=0
    for h in holes:
        p,v,r,d,j=h
        t=wall(body,p,v)
        if not t or t>3:
            thin+=1
            continue
        if through:
            # Stop immediately behind the first wall.
            cutter=manager.createCylinderOrCone(point(p,v,-.04),r,point(p,v,t+.025),r)
            tag=None
        else:
            h=adapt(h,t)
            if not h or any(body.pointContainment(C.Point3D.create(*q))!=F.PointContainment.PointInsidePointContainment
                            for q in probes(h,.08)):
                thin+=1
                continue
            tag=tool(h)
            cutter=manager.createSphere(C.Point3D.create(*tag[0]),tag[1])
        try:
            trial=manager.copy(out)
            if not manager.booleanOperation(trial,cutter,F.BooleanTypes.DifferenceBooleanType): continue
            if not trial.isSolid or trial.lumps.count!=out.lumps.count: continue
            if trial.faces.count!=out.faces.count+1: continue
            if through:
                # Require a continuous bore with a separate entry and exit.
                def bore(f):
                    g=C.Cylinder.cast(f.geometry)
                    if not g or abs(g.radius-r)>1e-5 or f.loops.count!=2: return False
                    axis=C.Vector3D.create(*v)
                    return (abs(g.axis.dotProduct(axis))>.99999 and
                        g.origin.vectorTo(point(p,v,0)).crossProduct(axis).length<1e-5)
                if not any(bore(f) for f in trial.faces): continue
            elif len(patches(trial,[tag]))!=1: continue
            out=trial
            accepted.append(None if through else (tag, .16 if r>.4 else .085))
            big+=int(r>.4)
            if len(accepted)>=limit: break
        except RuntimeError:
            continue
    if not accepted: raise ValueError(f'没有可用位置，壁厚或余量跳过 {thin}/{len(holes)}。请降低大孔占比或换个排列。')
    return out,accepted,thin,big

def patches(body,tools):
    found=[]
    for face in body.faces:
        g=C.Sphere.cast(face.geometry)
        if not g or face.loops.count!=1: continue
        if any(abs(g.radius-r)<1e-5 and math.dist(g.origin.asArray(),p)<1e-5 for p,r in tools):
            found.append(face)
    return found

def soften(result,tools):
    # Fusion's length unit is cm. Re-find edges after every topology change.
    ff=result.parentComponent.features.filletFeatures
    def attempt(tags, radius):
        try:
            faces=patches(result,tags)
            if len(faces)!=len(tags): return False
            edges=C.ObjectCollection.create()
            for f in faces:
                before=edges.count
                for e in f.edges:
                    if e.faces.count==2 and e.faces.item(0)!=e.faces.item(1):
                        edges.add(e)
                if edges.count==before: return False
            fi=ff.createInput()
            fi.edgeSetInputs.addConstantRadiusEdgeSet(edges,C.ValueInput.createByReal(radius),False)
            feature=ff.add(fi)
        except RuntimeError:
            return False
        if not feature: return False
        if feature.healthState==F.FeatureHealthStates.ErrorFeatureHealthState:
            if not feature.deleteMe(): raise ValueError('倒圆失败，无法撤回。请取消预览。')
            return False
        return True

    def blend(group):
        if not group: return 0
        tags=[t for t,r in group]
        target=min(r for t,r in group)
        if attempt(tags,target): return len(group)
        if len(group)>1:
            mid=len(group)//2
            return blend(group[:mid])+blend(group[mid:])
        for radius in (target*.65,.04,.02):
            if attempt(tags,radius): return 1
        return 0

    count=sum(blend([item for item in tools if item[1]==radius]) for radius in (.16,.085))
    return f'柔化 {count}/{len(tools)}' + ('，其余保留原边' if count<len(tools) else '')

def publish(design,body,out):
    comp=body.parentComponent
    if design.designType==F.DesignTypes.ParametricDesignType:
        bf=comp.features.baseFeatures.add()
        if not bf.startEdit(): raise ValueError('无法进入基础特征。')
        try:
            if not comp.bRepBodies.add(out,bf): raise ValueError('无法创建副本。')
        finally: bf.finishEdit()
        result=bf.bodies.item(0)
    else:
        result=comp.bRepBodies.add(out)
    if not result: raise ValueError('副本创建失败。')
    result.name='奶酪上壳 V5'
    try: result.appearance=body.appearance
    except RuntimeError: pass
    result.isLightBulbOn=True
    body.isLightBulbOn=False
    return result

def bind(event,base,callback,refs):
    class Handler(base):
        def __init__(self):
            super().__init__()
        def notify(self,args):
            try: callback(args)
            except Exception:
                C.Application.get().userInterface.messageBox(traceback.format_exc(),TITLE)
    handler=Handler()
    refs.append(handler)
    event.add(handler)

def created(args):
    session.clear()
    cache.clear()
    cmd=args.command
    inputs=cmd.commandInputs
    sel=inputs.addSelectionInput('outside','外表面','选择平面或凸圆柱面，最多 8 个')
    sel.addSelectionFilter('Faces')
    sel.setSelectionLimits(1,8)
    def slider(key,label,lo,hi,val):
        bar=inputs.addIntegerSliderCommandInput(key,label,lo,hi,False)
        bar.valueOne=val
        return bar
    seed=slider('seed','随机排列',1,500,42)
    size=slider('size','大孔占比 (%)',0,100,50)
    size.tooltip='按数量分配，剩余为小孔。0 全小，100 全大。'
    density=slider('density','疏密程度',1,100,50)
    limit=slider("limit","数量上限",1,64,64)
    mode=inputs.addBoolValueInput('through','穿透外壳',True,'',False)
    dice=inputs.addBoolValueInput('dice','随机三项',False,os.path.join(os.path.dirname(os.path.abspath(__file__)),'dice'),False)
    dice.tooltip='随机排列、大孔占比和疏密，保留数量上限与穿透设置'
    def roll(evt):
        if not evt.input or evt.input.id!='dice': return
        for bar,n in ((seed,500),(size,101),(density,100)):
            lo=0 if n==101 else 1
            bar.valueOne=lo+(bar.valueOne-lo+random.randrange(1,n))%n
    bind(cmd.inputChanged,C.InputChangedEventHandler,roll,session)
    counter=inputs.addTextBoxCommandInput("counter","","本次新增 —",1,True)
    status=inputs.addTextBoxCommandInput('info','','选面自动预览。关闭穿透时自动控制坑深。',3,True)
    def report(text):
        if status.text!=text: status.text=text
    def render(evt,preview):
        if preview:
            evt.isValidResult=False
        try:
            design=F.Design.cast(C.Application.get().activeProduct)
            if not design: raise ValueError('请进入设计工作区。')
            faces=[]
            for i in range(sel.selectionCount):
                entity=sel.selection(i).entity
                face=entity.nativeObject or entity
                if faces and (face.body!=faces[0].body or face in faces):
                    raise ValueError('请仅选同一实体上的不同面。')
                faces.append(face)
            if not faces: raise ValueError('请先选择上壳外表面。')
            body=faces[0].body
            if not body.isSolid or body.parentComponent!=design.activeComponent:
                raise ValueError('请取消命令，激活上壳零部件，再选择实体外表面。')
            if not cache or cache[0]!=faces:
                samples=[surface(f,i) for i,f in enumerate(faces)]
                edges=[p for f in faces for p in boundary(f,faces,True)]
                pools=prepare(samples,edges)
                cache[:]=[faces,True,list(zip(pools,[f.area for f in faces]))]
            holes=generate(cache[2],seed.valueOne,size.valueOne,density.valueOne,limit.valueOne)
            if not holes: raise ValueError('可用面积不足。请降低大孔占比或换个面。')
            out,tools,thin,big=cut(body,holes,mode.value,limit.valueOne)
            result=publish(design,body,out)
            note='镂空' if mode.value else soften(result,tools)
            label='实际镂空' if mode.value else '实际凹坑'
            line=f'{label} {len(tools)} 个 · 大 {big} / 小 {len(tools)-big}'
            info=f'已达上限。{note}。' if len(tools)>=limit.valueOne else f'跳过 {len(holes)-len(tools)} 个位置。{note}。'
            if big!=(len(tools)*size.valueOne+50)//100:
                info='空间或壁厚限制，未达到目标比例。'+info
            msg=line+'。'+info+'请复查截面。'
            if preview:
                if counter.text!=line: counter.text=line
                report(info+'请复查截面。')
                evt.isValidResult=True
            else:
                C.Application.get().userInterface.messageBox(msg,TITLE)
        except Exception as err:
            msg=str(err) if isinstance(err,ValueError) else traceback.format_exc()[-480:]
            if preview:
                if counter.text!="本次新增 —": counter.text="本次新增 —"
                report(msg)
            else:
                evt.executeFailed=True
                evt.executeFailedMessage=msg
    def clear(evt):
        cache.clear()
        session.clear()
    bind(cmd.executePreview,C.CommandEventHandler,lambda e:render(e,True),session)
    bind(cmd.execute,C.CommandEventHandler,lambda e:render(e,False),session)
    bind(cmd.destroy,C.CommandEventHandler,clear,session)

import threading, uuid
from . import update
_event_id=None

def start_check():
    global _event_id
    app=C.Application.get()
    key='CheeseLive_'+uuid.uuid4().hex
    event=app.registerCustomEvent(key)
    _event_id=key
    state={}
    def notify(args):
        if key!=_event_id: return
        ui=app.userInterface
        if args.additionalInfo=='ready':
            info=state['info']
            answer=ui.messageBox('发现新版 '+info[0]+'，来自 '+update.REPO+'。\\n'+info[3]+'\\n下载并替换插件文件？',TITLE,C.MessageBoxButtonTypes.YesNoButtonType)
            if answer==C.DialogResults.DialogYes:
                threading.Thread(target=worker,args=(True,),daemon=True).start()
        else:
            ui.messageBox(state['result'],TITLE)
    def worker(download=False):
        try:
            if download:
                info=state['info']
                data=update.get(info[1])
                if key!=_event_id: return
                backup=update.install(info,data)
                state['result']='已更新，请重启 Fusion。旧版备份在 '+str(backup)
            else:
                state['info']=update.check()
                if not state['info']: return
        except Exception as e:
            if not download: return
            state['result']='更新失败，请检查安装目录。'+str(e)
        if key==_event_id: app.fireCustomEvent(key,'done' if download else 'ready')
    bind(event,C.CustomEventHandler,notify,permanent)
    threading.Thread(target=worker,daemon=True).start()

def stop(context):
    global _event_id
    if _event_id:
        C.Application.get().unregisterCustomEvent(_event_id)
        _event_id=None
    ui=C.Application.get().userInterface
    panel=ui.allToolbarPanels.itemById(PANEL)
    control=panel.controls.itemById(ID) if panel else None
    if control: control.deleteMe()
    definition=ui.commandDefinitions.itemById(ID)
    if definition: definition.deleteMe()
    permanent.clear()
    session.clear()
    cache.clear()

def run(context):
    ui=C.Application.get().userInterface
    try:
        stop(context)
        panel=ui.allToolbarPanels.itemById(PANEL)
        if not panel: raise ValueError('请进入设计工作区的实体选项卡后重试。')
        definition=ui.commandDefinitions.addButtonDefinition(ID,TITLE,'给上壳添加可预览的随机球面凹坑')
        bind(definition.commandCreated,C.CommandCreatedEventHandler,created,permanent)
        panel.controls.addCommand(definition)
        try: start_check()
        except Exception: pass
        ui.messageBox('已加载。激活上壳，打开「实体 → 创建 → 奶酪纹理 V5.3.3」，或按 S 搜索「奶酪纹理 V5.3.3」。',TITLE)
    except Exception:
        ui.messageBox(traceback.format_exc(),TITLE)
