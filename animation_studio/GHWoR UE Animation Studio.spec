# -*- mode: python ; coding: utf-8 -*-


a = Analysis(
    ['app.py'],
    pathex=['vendor'],
    binaries=[],
    datas=[('data', 'data'), ('vendor/qbc', 'vendor/qbc'), ('vendor/ffmpeg', 'vendor/ffmpeg'), ('taller_blender.py', '.')],
    hiddenimports=['idioma_th', 'idioma_id', 'efectos_escena', 'escena_objetos', 'formas3d', 'tomas_escena', 'dibujo', 'datos_juego', 'clases_wt', 'cv2'],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['PySide6.QtWebEngineCore', 'PySide6.QtQml', 'PySide6.QtQuick', 'PySide6.Qt3DCore', 'tkinter', 'matplotlib'],
    noarchive=False,
    optimize=0,
)
# lo que sale de los juegos no viaja en el Studio: cada usuario lo arma desde su copia (datos_juego.py, ver LEEME_DATOS_DEL_JUEGO.md)
DEL_JUEGO = ('momentos.pkl', 'luces_lib.pkl', 'ska_biblioteca.pkl', 'template.ska', 'face_template.ska', 'skeleton.ske', '_escaneo_momentos2.pkl', 'utileria.pkl', 'pool_loops.pkl',
             'poses_boca.pkl', 'camaras_lista.pkl', 'fsb_modelo.bin', 'cantante_guitarra_crear.pkl', 'cantante_guitarra_prep.pkl', 'cantante_guitarra_script.pkl',
             'visemas_rb3.pkl', 'esqueleto_rb3.pkl', 'rb3_meta.pkl', 'pool_rb3.pkl', 'rb3_ref_guitarra.pkl')
a.datas = [d for d in a.datas if not (d[0].replace(chr(92), '/').startswith('data/') and d[0].replace(chr(92), '/').split('/')[-1] in DEL_JUEGO)]
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='GHWoR UE Animation Studio',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    icon='data/icon.ico',
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='Programa',
)
