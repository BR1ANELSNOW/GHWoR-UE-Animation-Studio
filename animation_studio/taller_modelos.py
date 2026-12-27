"""Mallas del taller en el proyecto, en el visor de juego y en el paquete de escena."""
from pathlib import Path
import hashlib
import io
import json
import numpy as np
from PIL import Image


def image_for(material):
    if isinstance(material,str):
        with Image.open(material) as image:
            img=image.convert('RGB')
        size=max(128,min(1024,2**round(np.log2(max(img.size)))))
        img=img.resize((size,size),Image.Resampling.LANCZOS)
    else:
        rgb=tuple(int(255*min(1,max(0,x))) for x in material)
        img=Image.new('RGB',(128,128),rgb)
    out=io.BytesIO()
    img.save(out,format='PNG')
    return out.getvalue()


def import_scene(ed,folder):
    data=json.loads((folder/'escena.json').read_text(encoding='utf8'))
    start=int(ed.linea.play)
    with np.load(folder/'salida.npz',allow_pickle=False) as result:
        end=start+(round(len(result['local'])*1000/60) if len(result['local']) else int(data['duration_ms']))
    if ed.plan.get('escenas') and (data['meshes'] or data['camera']):
        raise ValueError('La canción ya usa una escena de video. Abre un proyecto sin Fondo 360, Cubo ni Sphere para importar objetos.')
    meshes=[]
    for item in data['meshes']:
        with np.load(item['path'],allow_pickle=False) as values:
            p,uv=values['p'],values['uv']
        if p.ndim!=2 or p.shape[1]!=3 or len(p)%3 or not 0<len(p)<=65000 or uv.shape!=(len(p),2):
            raise ValueError('Malla inválida: '+item['name'])
        if not np.isfinite(p).all() or not np.isfinite(uv).all():raise ValueError('Coordenadas no válidas.')
        tex=image_for(item['material'])
        meshes.append(dict(name=item['name'],a=start,z=end,p=p,uv=uv,texture=tex))
    if not meshes and not data['camera']:return
    previous=[m for m in ed.plan.get('modelos_3d') or [] if m['a']!=start]
    if len({m['texture'] for m in previous+meshes})>8:raise ValueError('El escenario admite hasta ocho materiales distintos.')
    ed.push()
    ed.plan['modelos_3d']=previous+meshes
    if data['camera']:
        cameras=[x for x in ed.plan.get('tomas_escena') or [] if x['a']!=start]
        cameras.append(dict(a=start,z=end,claves=data['camera']))
        ed.plan['tomas_escena']=sorted(cameras,key=lambda c:c['a'])
    ed.linea.update()
    if ed.vista3d:ed.vista3d.update()


def add_objects(scene,plan):
    for i,item in enumerate(plan.get('modelos_3d') or []):
        p=item['p']
        name='taller_%d'%i
        material='taller_tex_'+hashlib.sha256(item['texture']).hexdigest()[:12]
        if material not in scene.texs:
            scene.texs[material]=Image.open(io.BytesIO(item['texture'])).convert('RGB')
        ix=np.arange(len(p)).reshape(-1,3)
        scene.objeto(name,(p,item['uv'],ix))
        scene.mat[name]=material
        scene.pone(item['a'],name,item['z'])


def draw(view,mvp):
    from PySide6 import QtGui,QtOpenGL
    ed=view.escena.ed
    models=ed.plan.get('modelos_3d') or []
    if not models:return
    active=[item for item in models if item['a']<=ed.linea.play<item['z']]
    cache=view.__dict__.setdefault('taller_gl',{})
    gl=view.gl
    base=view._base_escena()
    program=view.prog
    cull=gl.glIsEnabled(0x0B44)
    gl.glDisable(0x0B44)
    try:
        for item in active:
            ident=id(item)
            if ident not in cache:
                p=item['p']
                vertices=np.ones((len(p),11),dtype='f4')
                vertices[:,:3]=p
                tri=p.reshape(-1,3,3)
                n=np.cross(tri[:,1]-tri[:,0],tri[:,2]-tri[:,0])
                n/=np.maximum(np.linalg.norm(n,axis=1,keepdims=True),1e-8)
                vertices[:,3:6]=np.repeat(n,3,axis=0)
                vertices[:,9:]=item['uv']
                vao=QtOpenGL.QOpenGLVertexArrayObject(view)
                vbo=QtOpenGL.QOpenGLBuffer(QtOpenGL.QOpenGLBuffer.VertexBuffer)
                vao.create()
                vbo.create()
                vbo.bind()
                vbo.allocate(vertices.tobytes(),vertices.nbytes)
                vbo.release()
                view._atributos(vao,vbo)
                program.bind()
                img=QtGui.QImage.fromData(item['texture'])
                tex=QtOpenGL.QOpenGLTexture(img,QtOpenGL.QOpenGLTexture.GenerateMipMaps)
                tex.setWrapMode(QtOpenGL.QOpenGLTexture.Repeat)
                cache[ident]=(vao,vbo,tex,item)
            vao,vbo,tex,_=cache[ident]
            program.setUniformValue(view._loc('mvp'),QtGui.QMatrix4x4(*(mvp@base).ravel().tolist()))
            program.setUniformValue1i(view._loc('clase'),0)
            program.setUniformValue1i(view._loc('tex'),0)
            program.setUniformValue1i(view._loc('usaTex'),int(view.texturas))
            tex.bind(0)
            vao.bind()
            gl.glDrawArrays(4,0,len(item['p']))
            vao.release()
            tex.release()
    finally:
        program.setUniformValue1i(view._loc('usaTex'),0)
        program.setUniformValue(view._loc('mvp'),QtGui.QMatrix4x4(*mvp.ravel().tolist()))
        if cull:gl.glEnable(0x0B44)
