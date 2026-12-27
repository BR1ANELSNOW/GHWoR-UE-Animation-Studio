"""Edición de poses WoR y conexión con el editor 3D de Blender."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import uuid

import numpy as np
from PySide6 import QtCore, QtWidgets as W
import core
import datos_juego
import judy
import mocap
from qblib import key


def blender_path():
    candidates=sorted(Path(os.environ.get('ProgramFiles','C:/Program Files')).glob('Blender Foundation/*/blender.exe'),reverse=True)
    if shutil.which('blender'): candidates.append(Path(shutil.which('blender')))
    return next((p for p in candidates if p.is_file()),None)


def save_clip(clip,sk,name,data=None):
    if not clip.rot and not clip.trans:raise ValueError('Primero agrega una clave o importa una animación.')
    data=clip.to_ska(sk) if data is None else data
    decoded=core.Clip.from_ska(data)
    if decoded.nbones!=128:raise ValueError('La animación no corresponde a WoR.')
    k=key('studio_pose_'+hashlib.sha256(data).hexdigest())&0xffffffff
    mocap.CARPETA.mkdir(exist_ok=True,parents=True)
    path=mocap.CARPETA/('%08x.ska'%k)
    path.write_bytes(data)
    registry={'%08x'%i:v for i,v in mocap.lista().items()}
    registry['%08x'%k]=[name,round(decoded.frames/60,2)]
    temp=mocap.CARPETA/('poses-'+uuid.uuid4().hex+'.tmp')
    temp.write_text(json.dumps(registry,ensure_ascii=False),encoding='utf8')
    os.replace(temp,mocap.CARPETA/'mocaps.json')
    return k,data


def load_animation(path,sk):
    with np.load(path,allow_pickle=False) as source:
        local=source['local']
        if local.ndim!=4 or local.shape[1:]!=(128,4,4) or not 1<=len(local)<=65000 or not np.isfinite(local).all():
            raise ValueError('La animación de Blender está incompleta o excede el límite de cuadros.')
    clip=core.Clip()
    clip.frames=len(local)
    for b in range(sk.n):
        previous=None
        for i,m in enumerate(local[:,b]):
            if previous is not None and i+1<len(local) and np.allclose(m,previous,atol=.00005):continue
            q=core.mat_to_quat(m[:3,:3])
            clip.set_rot(b,i,q)
            delta=m[:3,3]-sk.rest_t[b]
            if np.linalg.norm(delta)>1e-5 or b in clip.trans:
                clip.trans.setdefault(b,{})[i]=delta
            previous=m
    return clip


def cargar(ed,folder,name):
    from taller_modelos import import_scene
    from idioma import traducir
    with np.load(folder/'salida.npz',allow_pickle=False) as result:
        animated=bool(len(result['local']))
    sk=core.Skeleton(datos_juego.esqueleto_wor() or datos_juego.esqueleto())
    clip=load_animation(folder/'salida.npz',sk) if animated else None
    scene=json.loads((folder/'escena.json').read_text(encoding='utf8'))
    if not animated and not scene['meshes'] and not scene['camera']:
        raise ValueError(traducir('El archivo no contiene modelos, cámaras ni animaciones compatibles.'))
    import_scene(ed,folder)
    if clip is not None:
        save_clip(clip,sk,name)
        ed.llenar_biblioteca()
        ed.nav.mostrar('anim')
        ed.info_sel.setText('Animación guardada en Animaciones personalizadas.')
    else:
        ed.info_sel.setText('Escena importada en el cabezal actual.')


def importar_blender(ed):
    from idioma import traducir
    path,_=W.QFileDialog.getOpenFileName(ed,traducir('Importar de Blender'),'',
        traducir('Archivos de Blender (*.blend);;Animación enviada desde Blender (salida.npz)'))
    if not path:return
    selected=Path(path)
    if selected.suffix.lower()=='.npz':
        try:cargar(ed,selected.parent,selected.parent.name)
        except Exception as exc:W.QMessageBox.warning(ed,traducir('Importar de Blender'),str(exc))
        return
    exe=blender_path()
    if not exe:
        path,_=W.QFileDialog.getOpenFileName(ed,traducir('Elegir Blender'),'','Blender (blender.exe)')
        if not path:return
        exe=Path(path)
    folder=Path(tempfile.mkdtemp(prefix='GHWoR_Blender_'))
    sk=core.Skeleton(datos_juego.esqueleto_wor() or datos_juego.esqueleto())
    np.savez_compressed(folder/'entrada.npz',parent=np.asarray(sk.parent),bind=judy.rest_globales(sk),
                        names=np.array([sk.name(i) for i in range(sk.n)]))
    script=Path(__file__).with_name('taller_blender.py')
    process=QtCore.QProcess(ed)
    process.setWorkingDirectory(str(exe.parent))
    process.setProcessChannelMode(QtCore.QProcess.MergedChannels)
    process.setProgram(str(exe))
    process.setArguments(['--background','--factory-startup','--disable-autoexec',str(selected),
                          '--python-exit-code','1','--python',str(script),'--',str(folder),'importar'])
    ed.b_blender.setEnabled(False)
    ed.b_blender.setText('Importando…')
    def finished(code,*_):
        ed.b_blender.setText('Importar de Blender')
        ed.b_blender.setEnabled(True)
        try:
            if code or not (folder/'salida.npz').is_file():
                detail=bytes(process.readAllStandardOutput()).decode('utf8','replace').strip().splitlines()
                raise ValueError(traducir('No se pudo importar el archivo de Blender.')+'\n'+ '\n'.join(detail[-4:]))
            cargar(ed,folder,selected.stem)
        except Exception as exc:W.QMessageBox.warning(ed,traducir('Importar de Blender'),str(exc))
        finally:
            shutil.rmtree(folder,ignore_errors=True)
            process.deleteLater()
    process.finished.connect(finished)
    process.errorOccurred.connect(lambda error:finished(1) if error==QtCore.QProcess.FailedToStart else None)
    process.start()
