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
