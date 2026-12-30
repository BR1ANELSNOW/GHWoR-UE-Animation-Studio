# GHWoR UE Animation Studio

Editor de canciones, cámaras, animaciones, luces y lipsync para **GHWoR: Ultimate Edition** en Windows.

Preparado para Ultimate Edition 2.5.0: usa también las cámaras, los loops y las animaciones de las canciones importadas desde los otros Guitar Hero. Si las importaste con una versión anterior, volvé a importarlas desde DLC > Importar. Si habías editado alguna y el launcher la vuelve a convertir, abrila y elegí «Seguir con mi versión»: tu edición pasa a la canción nueva.

## Usarlo

1. Bajá el ZIP de [Releases](../../releases), extraelo entero y abrí `GHWoR UE Animation Studio.exe`.
2. La primera vez elegí la carpeta de Ultimate Edition (la que tiene `GHWoRRecomp.exe`). Lee de ahí personajes, instrumentos, escenarios, cámaras, animaciones y luces; tarda uno o dos minutos, una sola vez.
3. Abrí una canción: un CON / LIVE de Rock Band 3, una carpeta de Clone Hero, una de Stage Tour o un custom hecho con el Studio.

Las cámaras de los momentos se eligen con cortes, como en Guitar Hero Metallica: Moment01 a 03 son las del cantante o la banda, 04 a 06 las del guitarrista y 07 a 09 las del bajista. Muestran el clip que esté corriendo en ese instante, así que con dos clips a la vez podés pasar de uno al otro.

Cada animación trae juntas todas sus cámaras (por ejemplo `s_american_01`: la c01 en Moment01 y la c02 en Moment02). Con clic derecho > **Elegir el cuadro inicial…** un clip, un momento o un loop puede arrancar por la mitad de su animación.

FFmpeg ya viene adentro: no hay que instalar nada. El Studio no trae archivos de los juegos: ver [LEEME_DATOS_DEL_JUEGO.md](animation_studio/LEEME_DATOS_DEL_JUEGO.md).

Para animar en Blender (4.2 o más nuevo, no viene incluido) instalá el complemento `GHWoR_Blender.zip`. Ver [cómo se usa](wor_addon/README.md).

## Compilar

Python 3.12 de 64 bits. Desde esta carpeta:

    powershell -ExecutionPolicy Bypass -File build.ps1

El resultado queda en `..\Programa`. `ffmpeg.exe` pesa más de lo que acepta GitHub: si lo tenés en el PATH, el script lo copia solo; si no, ponelo en `animation_studio\vendor\ffmpeg` (versión completa de [gyan.dev](https://www.gyan.dev/ffmpeg/builds/)).

- `animation_studio\`: el código del Studio (arranca con `python app.py`).
- `tools\qbc\`: fuente del compilador de scripts (licencia MIT).
- `wor_addon\`: fuente del complemento para Blender; `python wor_addon/package.py` arma `GHWoR_Blender.zip`.

## Agradecimientos

A [AkibaKomori50](https://github.com/AkibaKomori50), por probar el Studio, encontrar errores y proponer mejoras: gracias a sus aportes aparecen los personajes en las instalaciones limpias y los loops y los momentos de cada músico tienen su propia categoría, y las cámaras de los momentos se eligen por músico.

## Licencias

FFmpeg se distribuye bajo GPL v3 ([licencia](animation_studio/vendor/ffmpeg/LICENSE), [versión y fuente](animation_studio/vendor/ffmpeg/README.txt)). QBC, bajo [licencia MIT](tools/qbc/LICENSE).
