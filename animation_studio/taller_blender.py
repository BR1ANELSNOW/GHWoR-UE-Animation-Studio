"""Panel WoR para el Blender que acompaña al importador de GH Recomp."""
import json
import math
from pathlib import Path
import sys
import traceback
import bpy
import numpy as np
from mathutils import Matrix,Vector

args=sys.argv[sys.argv.index('--')+1:]
folder=Path(args[0])
source=np.load(folder/'entrada.npz',allow_pickle=False) if (folder/'entrada.npz').exists() else None
parents=source['parent'] if source is not None else None
bind=source['bind'] if source is not None else None
root_axis=np.eye(4)
root_axis[:3,:3]=[[0,0,-1],[-1,0,0],[0,1,0]]


def name(i):return '%03d %s'%(i,source['names'][i])


def create_rig():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene=bpy.context.scene
    scene.render.fps=60
    scene.frame_start=1
    scene.frame_end=int(source['frames'])
    arm=bpy.data.armatures.new('Esqueleto WoR')
    rig=bpy.data.objects.new('Músico WoR',arm)
    bpy.context.collection.objects.link(rig)
    bpy.context.view_layer.objects.active=rig
    rig.select_set(True)
    rig.show_in_front=True
    arm.display_type='STICK'
    bpy.ops.object.mode_set(mode='EDIT')
    bones=[]
    for i,m in enumerate(bind):
        bone=arm.edit_bones.new(name(i))
        bone.head=Vector(m[:3,3])
        bone.tail=bone.head+Vector(m[:3,1])*.045
        bone.align_roll(Vector(m[:3,2]))
        bones.append(bone)
    for i,parent in enumerate(parents):
        if parent>=0:bones[i].parent=bones[parent]
    bpy.ops.object.mode_set(mode='OBJECT')
    if 'mesh_pos' in source:reference(rig)
    if 'pose' in source:
        for frame,local in zip(source['keys'],source['pose']):
            world=[]
            for i,m in enumerate(local):
                world.append(world[parents[i]]@m if parents[i]>=0 else m)
                b=rig.pose.bones[name(i)]
                rest=rig.data.bones[name(i)].matrix_local
                parent=rig.data.bones[name(parents[i])].matrix_local if parents[i]>=0 else Matrix.Identity(4)
                b.matrix_basis=rest.inverted()@parent@Matrix(m.tolist())
                b.rotation_mode='QUATERNION'
                b.keyframe_insert(data_path='location',frame=int(frame)+1)
                b.keyframe_insert(data_path='rotation_quaternion',frame=int(frame)+1)
    scene.frame_set(1)
    bpy.context.view_layer.objects.active=rig
    bpy.ops.object.mode_set(mode='POSE')
    return rig


def reference(rig):
    mesh=bpy.data.meshes.new('Personaje de referencia')
    mesh.from_pydata(source['mesh_pos'].tolist(),[],source['mesh_caras'].reshape(-1,3).tolist())
    obj=bpy.data.objects.new('Referencia del músico',mesh)
    obj['wor_reference']=True
    bpy.context.collection.objects.link(obj)
    uv=mesh.uv_layers.new()
    for loop in mesh.loops:
        u,v=source['mesh_uv'][loop.vertex_index]
        uv.data[loop.index].uv=(float(u),1-float(v))
    for i in range(128):obj.vertex_groups.new(name=name(i))
    for i,(ids,weights) in enumerate(zip(source['mesh_bones'],source['mesh_w'])):
        for b,w in zip(ids,weights):
            if w>0:obj.vertex_groups[int(b)].add([i],float(w),'REPLACE')
    armature=obj.modifiers.new('Esqueleto','ARMATURE')
    armature.object=rig
    materials=json.loads(str(source['materials']))
    for index,path in materials.items():
        material=bpy.data.materials.new('Malla '+index)
        material.use_nodes=True
        node=material.node_tree.nodes.new('ShaderNodeTexImage')
        node.image=bpy.data.images.load(path)
        shader=material.node_tree.nodes.get('Principled BSDF')
        material.node_tree.links.new(node.outputs['Color'],shader.inputs['Base Color'])
        mesh.materials.append(material)
        for face in mesh.polygons:
            if source['mesh_mesh'][face.vertices[0]]==int(index):face.material_index=len(mesh.materials)-1


def sample(rig,scene):
    if scene.frame_end-scene.frame_start>=65000:raise ValueError('Acorta el intervalo a menos de 65.000 cuadros.')
    original=scene.frame_current
    frames=[]
    try:
        for t in range(scene.frame_start,scene.frame_end+1):
            scene.frame_set(t)
            matrices=np.array([rig.pose.bones[name(i)].matrix for i in range(128)])
            local=np.array([np.linalg.inv(matrices[p])@matrices[i] if p>=0 else np.linalg.inv(root_axis)@matrices[i] for i,p in enumerate(parents)])
            if not np.allclose(np.linalg.det(local[:,:3,:3]),1,atol=.003):
                raise ValueError('WoR no admite escala animada de huesos. Aplica la escala en Blender.')
            frames.append(local)
    finally:scene.frame_set(original)
    return np.asarray(frames,dtype='f4')


def texture(material,index):
    if material and material.use_nodes:
        nodes=material.node_tree.nodes
        shader=next((n for n in nodes if n.type=='BSDF_PRINCIPLED'),None)
        slot=shader.inputs['Base Color'] if shader else None
        image=slot.links[0].from_node.image if slot and slot.is_linked and slot.links[0].from_node.type=='TEX_IMAGE' else None
        if image:
            target=folder/('modelo_%d.png'%index)
            image.save(filepath=str(target))
            return str(target)
        if slot and slot.is_linked:raise ValueError('Hornea los nodos de color a una imagen antes de enviarlos.')
        if slot:return list(slot.default_value[:3])
    return list(material.diffuse_color[:3]) if material else [.7,.7,.7]


def scene_meshes(scene):
    meshes=[]
    for obj in scene.objects:
        if obj.type!='MESH' or obj.get('wor_reference') or obj.hide_render:continue
        evaluation=obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
        mesh=evaluation.to_mesh()
        try:
            mesh.calc_loop_triangles()
            uv=mesh.uv_layers.active
            for slot in sorted({tri.material_index for tri in mesh.loop_triangles}):
                material=mesh.materials[slot] if slot<len(mesh.materials) else None
                color=texture(material,len(meshes))
                if isinstance(color,str) and not uv:raise ValueError('Falta el mapa UV de '+obj.name)
                verts=[]
                coords=[]
                for tri in mesh.loop_triangles:
                    if tri.material_index!=slot:continue
                    for loop in tri.loops:
                        point=evaluation.matrix_world@mesh.vertices[mesh.loops[loop].vertex_index].co
                        verts.append([point.x,point.z,-point.y])
                        u,v=uv.data[loop].uv if uv else (0,0)
                        coords.append([u,1-v])
                if len(verts)>65000:raise ValueError('Reduce los triángulos de '+obj.name+' o divide la malla.')
                path=folder/('malla_%d.npz'%len(meshes))
                np.savez_compressed(path,p=np.array(verts,dtype='f4'),uv=np.array(coords,dtype='f4'))
                meshes.append(dict(name=obj.name,path=str(path),material=color))
        finally:evaluation.to_mesh_clear()
    return meshes


def camera(scene):
    if not scene.camera:return []
    original=scene.frame_current
    keys=[]
    try:
        frames=sorted(set(range(scene.frame_start,scene.frame_end+1,5))|{scene.frame_end})
        for frame in frames:
            scene.frame_set(frame)
            cam=scene.camera.evaluated_get(bpy.context.evaluated_depsgraph_get())
            pos=cam.matrix_world.translation
            aim=pos+cam.matrix_world.to_quaternion()@Vector((0,0,-1))
            convert=lambda p:[p.x,p.z,-p.y]
            keys.append([(frame-scene.frame_start)/max(1,scene.frame_end-scene.frame_start),convert(pos),convert(aim),math.degrees(cam.data.angle_x),0])
    finally:scene.frame_set(original)
    return keys


class Send(bpy.types.Operator):
    bl_idname='wor.send'
    bl_label='Enviar a Studio'
    def execute(self,context):
        try:
            rig=bpy.data.objects.get('Músico WoR')
            scene=context.scene
            local=sample(rig,scene) if rig else np.empty((0,128,4,4),dtype='f4')
            data=dict(meshes=scene_meshes(scene),camera=camera(scene),
                      duration_ms=round((scene.frame_end-scene.frame_start+1)*1000*scene.render.fps_base/scene.render.fps))
            (folder/'escena.json').write_text(json.dumps(data,ensure_ascii=False),encoding='utf8')
            np.savez_compressed(folder/'salida.tmp.npz',local=local)
            (folder/'salida.tmp.npz').replace(folder/'salida.npz')
            if self is not None:self.report({'INFO'},'Listo. Usa Importar de Blender en Studio.')
            return {'FINISHED'}
        except Exception as exc:
            traceback.print_exc()
            if self is None:raise
            self.report({'ERROR'},str(exc))
            return {'CANCELLED'}


class Panel(bpy.types.Panel):
    bl_label='GHWoR UE Animation Studio'
    bl_idname='VIEW3D_PT_wor'
    bl_space_type='VIEW_3D'
    bl_region_type='UI'
    bl_category='WoR'
    def draw(self,context):
        self.layout.label(text='Animación · 60 fps')
        self.layout.operator('wor.send',icon='EXPORT')
        self.layout.label(text='Modelos con UV y color base')
        self.layout.label(text='Cámara activa de la escena')


if 'importar' in args:
    if bpy.context.scene.frame_end-bpy.context.scene.frame_start>65000:
        raise ValueError('El intervalo supera los 65.000 cuadros.')
    bpy.context.scene.frame_set(bpy.context.scene.frame_start)
    if Send.execute(None,bpy.context)!={'FINISHED'}:raise ValueError('No se pudo importar el archivo.')
else:
    bpy.utils.register_class(Send)
    bpy.utils.register_class(Panel)
    create_rig()
