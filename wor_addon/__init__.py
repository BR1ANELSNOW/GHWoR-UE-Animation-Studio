"""Panel WoR para el Blender que acompaña al importador de GH Recomp."""
import json
import math
from pathlib import Path
import sys
import traceback
import bpy
import numpy as np
from mathutils import Matrix,Vector

root_axis=np.eye(4)
root_axis[:3,:3]=[[0,0,-1],[-1,0,0],[0,1,0]]


def name(i):return '%03d hueso_%03d'%(i,i)


def create_rig(bind,parents):

    scene=bpy.context.scene
    scene.render.fps=60
    scene.frame_start=1
    scene.frame_end=240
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

    scene.frame_set(1)
    bpy.context.view_layer.objects.active=rig
    bpy.ops.object.mode_set(mode='POSE')
    return rig


def sample(rig,scene):
    if scene.frame_end-scene.frame_start>=65000:raise ValueError('Acorta el intervalo a menos de 65.000 cuadros.')
    original=scene.frame_current
    names={int(b.name.split(' ')[0]):b.name for b in rig.pose.bones if b.name.split(' ')[0].isdigit()}
    if set(names)!=set(range(128)):raise ValueError('Se necesitan los 128 huesos numerados de WoR.')
    parents=[int(rig.pose.bones[names[i]].parent.name.split(' ')[0]) if rig.pose.bones[names[i]].parent else -1 for i in range(128)]
    frames=[]
    try:
        for t in range(scene.frame_start,scene.frame_end+1):
            scene.frame_set(t)
            matrices=np.array([rig.pose.bones[names[i]].matrix for i in range(128)])
            local=np.array([np.linalg.inv(matrices[p])@matrices[i] if p>=0 else np.linalg.inv(root_axis)@matrices[i] for i,p in enumerate(parents)])
            if not np.allclose(np.linalg.det(local[:,:3,:3]),1,atol=.003):
                raise ValueError('WoR no admite escala animada de huesos. Aplica la escala en Blender.')
            frames.append(local)
    finally:scene.frame_set(original)
    return np.asarray(frames,dtype='f4')


def texture(material,index,folder):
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


def scene_meshes(scene,folder):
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
                color=texture(material,len(meshes),folder)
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


import struct
from bpy_extras.io_utils import ImportHelper,ExportHelper
from mathutils import Quaternion


def skeleton(path):
    data=Path(path).read_bytes()
    if len(data)<0x1080:raise ValueError('Archivo .ske incompleto.')
    names,parents=struct.unpack_from('>2I',data,16)
    keys=struct.unpack_from('>128I',data,names)
    links=struct.unpack_from('>128I',data,parents)
    if len(set(keys))!=128:raise ValueError('El esqueleto no es compatible con WoR.')
    ids=[keys.index(k) if k in keys else -1 for k in links]
    matrices=[]
    for i,parent in enumerate(ids):
        if parent>=i:raise ValueError('Jerarquía de huesos incompatible.')
        t=struct.unpack_from('>3f',data,0x80+16*i)
        x,y,z,w=struct.unpack_from('>4f',data,0x880+16*i)
        local=np.array(Quaternion((w,x,y,z)).to_matrix().to_4x4())
        local[:3,3]=t
        matrices.append((matrices[parent] if parent>=0 else root_axis)@local)
    return np.array(matrices),ids


class Rig(bpy.types.Operator,ImportHelper):
    bl_idname='wor.create_rig'
    bl_label='Crear rig WoR'
    filename_ext='.ske'
    filter_glob:bpy.props.StringProperty(default='*.ske;*.ske.xen',options={'HIDDEN'})
    def execute(self,context):
        try:
            if bpy.data.objects.get('Músico WoR'):raise ValueError('La escena ya tiene un rig WoR.')
            bind,parents=skeleton(self.filepath)
            if context.object and context.object.mode!='OBJECT':bpy.ops.object.mode_set(mode='OBJECT')
            bpy.ops.object.select_all(action='DESELECT')
            create_rig(bind,parents)
        except Exception as exc:
            self.report({'ERROR'},str(exc))
            return {'CANCELLED'}
        return {'FINISHED'}


class Send(bpy.types.Operator,ExportHelper):
    bl_idname='wor.send'
    bl_label='Enviar a Studio'
    filename_ext='.npz'
    filter_glob:bpy.props.StringProperty(default='*.npz',options={'HIDDEN'})
    def invoke(self,context,event):
        root=Path(bpy.data.filepath).parent if bpy.data.filepath else Path.home()
        self.filepath=str(root/'WoR_Studio'/'salida.npz')
        context.window_manager.fileselect_add(self)
        return {'RUNNING_MODAL'}
    def execute(self,context):
        try:
            folder=Path(self.filepath).parent
            folder.mkdir(parents=True,exist_ok=True)
            scene=context.scene
            rig=bpy.data.objects.get('Músico WoR')
            if rig and scene.render.fps/scene.render.fps_base!=60:raise ValueError('Configura la escena a 60 fps.')
            local=sample(rig,scene) if rig else np.empty((0,128,4,4),dtype='f4')
            frame=scene.frame_current
            try:
                scene.frame_set(scene.frame_start)
                data=dict(meshes=scene_meshes(scene,folder),camera=camera(scene),
                          duration_ms=round((scene.frame_end-scene.frame_start+1)*1000*scene.render.fps_base/scene.render.fps))
            finally:scene.frame_set(frame)
            if not rig and not data['meshes'] and not data['camera']:raise ValueError('No hay objetos compatibles para enviar.')
            (folder/'escena.json').write_text(json.dumps(data,ensure_ascii=False),encoding='utf8')
            np.savez_compressed(folder/'salida.tmp.npz',local=local)
            (folder/'salida.tmp.npz').replace(folder/'salida.npz')
            self.report({'INFO'},'Importa salida.npz en Studio.')
            return {'FINISHED'}
        except Exception as exc:
            self.report({'ERROR'},str(exc))
            return {'CANCELLED'}


class Panel(bpy.types.Panel):
    bl_label='GHWoR UE Animation Studio'
    bl_idname='VIEW3D_PT_wor'
    bl_space_type='VIEW_3D'
    bl_region_type='UI'
    bl_category='WoR'
    def draw(self,context):
        self.layout.operator('wor.create_rig',icon='ARMATURE_DATA')
        self.layout.operator('wor.send',icon='EXPORT')
        self.layout.label(text='128 huesos · 60 fps')


classes=(Rig,Send,Panel)
def register():
    for cls in classes:bpy.utils.register_class(cls)
def unregister():
    for cls in reversed(classes):bpy.utils.unregister_class(cls)
