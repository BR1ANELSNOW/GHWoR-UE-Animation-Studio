"""Arma GHWoR_Blender.zip (el complemento que se instala en Blender) en la carpeta Codigo: python wor_addon/package.py"""
from pathlib import Path
import zipfile
C=Path(__file__).resolve().parent.parent          # carpeta Codigo
src=(C/'animation_studio'/'taller_blender.py').read_text('utf8')
header=src[:src.index('args=sys.argv')]
body=src[src.index('root_axis='):src.index('class Send')]
body=body.replace("    bpy.ops.wm.read_factory_settings(use_empty=True)","")
body=body.replace("    scene.frame_end=int(source['frames'])","    scene.frame_end=240")
body=body.replace("    if 'mesh_pos' in source:reference(rig)","")
body=body[:body.index("    if 'pose' in source:")]+body[body.index('    scene.frame_set(1)'):]
body=body[:body.index('def reference(')]+body[body.index('def sample('):]
body=body.replace("def name(i):return '%03d %s'%(i,source['names'][i])","def name(i):return '%03d hueso_%03d'%(i,i)")
body=body.replace('    frames=[]',"""    names={int(b.name.split(' ')[0]):b.name for b in rig.pose.bones if b.name.split(' ')[0].isdigit()}
    if set(names)!=set(range(128)):raise ValueError('Se necesitan los 128 huesos numerados de WoR.')
    parents=[int(rig.pose.bones[names[i]].parent.name.split(' ')[0]) if rig.pose.bones[names[i]].parent else -1 for i in range(128)]
    frames=[]""")
body=body.replace('rig.pose.bones[name(i)].matrix','rig.pose.bones[names[i]].matrix')
body=body.replace('def texture(material,index):','def texture(material,index,folder):').replace('def scene_meshes(scene):','def scene_meshes(scene,folder):').replace('texture(material,len(meshes))','texture(material,len(meshes),folder)')
body=body.replace('def create_rig():','def create_rig(bind,parents):')
code=header+body+(C/'wor_addon'/'operators.py').read_text('utf8')
(C/'wor_addon'/'__init__.py').write_text(code,encoding='utf8')
with zipfile.ZipFile(C/'GHWoR_Blender.zip','w',zipfile.ZIP_DEFLATED) as archive:
    for name in ['blender_manifest.toml','__init__.py','README.md']:
        archive.write(C/'wor_addon'/name,name)
