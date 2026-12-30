"""Idioma de la interfaz del Studio: espanol (el del codigo) o ingles.

Se elige en la pantalla de inicio y se guarda en Usuario/idioma.txt; se aplica al abrir el Studio.
En ingles se interceptan los textos de Qt (botones, etiquetas, menus, avisos, arbol de la biblioteca...) y se traducen:
1) frase entera (TEXTOS), 2) plantillas con %s/%d (se reconocen con los valores ya puestos), 3) palabras y frases sueltas (PALABRAS).
"""
import carpeta_propia
import os, pathlib, re

IDIOMAS = (('es', 'Español'), ('en', 'English'), ('th', 'ไทย'), ('id', 'Bahasa Indonesia'))


def _archivo():
    return carpeta_propia.DATOS / 'idioma.txt'


def actual():
    try:
        v = _archivo().read_text(encoding='utf8').strip()
        return v if v in dict(IDIOMAS) else 'es'
    except Exception: return 'es'


def guardar(cod):
    try:
        f = _archivo(); f.parent.mkdir(parents=True, exist_ok=True); f.write_text(cod, encoding='utf8')
    except Exception: pass


TEXTOS = {
    'Elegir el cuadro inicial…': 'Choose the start frame…',
    'Cuadro inicial': 'Start frame',
    'En qué cuadro de la animación arranca este bloque. La vista muestra ese cuadro.': 'The frame of the animation where this block starts. The preview shows that frame.',
    'Editar la cámara %d…': 'Edit camera %d…',
    '%s  ·  %.1f s  ·  %d cámaras': '%s  ·  %.1f s  ·  %d cameras',
    'MOMENTO de %s con sus %d cámaras: %s. Se ven en ese orden; en la fila de cámaras elegís cuál y cuándo.': '%s MOMENT with its %d cameras: %s. They show in that order; in the camera row you choose which one and when.',
    'Trae %d cámara(s) propia(s), que se ven en ese orden. %s': 'It brings %d camera(s) of its own, shown in that order. %s',
    'Clip con cámara: %s · inicio %.2f s · largo %.2f s · su cámara se elige en la fila de cámaras · arranca en el cuadro %d de su animación': 'Clip with camera: %s · start %.2f s · length %.2f s · its camera is chosen in the camera row · starts at frame %d of its animation',
    'Cámaras de momentos y clips': 'Moment and clip cameras',
    'Cantante o banda': 'Vocalist or band',
    'Con cámara animada': 'With animated camera',
    'Solo la cámara': 'Camera only',
    'La cámara %d del momento o clip que esté corriendo ahí. Poné primero el momento y después elegí con qué cámara se ve.': 'Camera %d of the moment or clip playing there. Place the moment first, then choose which camera shows it.',
    'Que lo filme su cámara': 'Film it with its own camera',
    'Ese clip no tiene una cámara que se pueda usar acá.': 'That clip has no camera that can be used here.',
    'Ahí no corre ningún momento o clip con esa cámara: en el juego no se ve.': 'No moment or clip with that camera is playing there: it will not show in the game.',
    'En el cabezal muestra: %s. %s': 'At the playhead it shows: %s. %s',
    'En el cabezal no corre ningún momento o clip con esa cámara. %s': 'No moment or clip with that camera is playing at the playhead. %s',
    'Clip con cámara: %s · inicio %.2f s · largo %.2f s · su cámara se elige en la fila de cámaras': 'Clip with camera: %s · start %.2f s · length %.2f s · its camera is chosen in the camera row',
    'Volviste a importar esta canción y pasé tu edición a la nueva. No encontré lugar para %d clip(s): revisalos.': 'You imported this song again and your edit was moved to the new one. No place was found for %d clip(s): please check them.',
    'Loops (se repiten)': 'Loops (repeat)',
    'Loops': 'Loops',
    'Momentos por músico': 'Moments by musician',
    'Momentos': 'Moments',
    'Animaciones de canciones': 'Animations from songs',
    'Momento: %s (%s) · %s · %.1f s': 'Moment: %s (%s) · %s · %.1f s',
    'LOOP de %s: se repite hasta el siguiente de esa fila. No cambia la cámara.': '%s LOOP: repeats until the next one in that row. Does not change the camera.',
    'LOOP de %s, de World Tour: se repite hasta el siguiente de esa fila y viaja adentro de la canción. No cambia la cámara.': '%s LOOP, from World Tour: repeats until the next one in that row and travels inside the song. Does not change the camera.',
    'LOOP de %s, de Rock Band 3: se repite hasta el siguiente de esa fila y viaja adentro de la canción. No cambia la cámara.': '%s LOOP, from Rock Band 3: repeats until the next one in that row and travels inside the song. Does not change the camera.',
    'MOMENTO de %s: hace este clip una sola vez, durante %.1f s, y después sigue con su loop. %s': '%s MOMENT: does this clip once, for %.1f s, and then goes back to the loop. %s',
    'Guitarrista y bajista': 'Guitarist and bassist', 'guitarrista y bajista': 'guitarist and bassist',
    'Sirve para los dos: soltala en la fila del guitarrista o en la del bajista.': 'It works for both: drop it on the guitarist row or on the bassist row.',
    'Importar de Blender': 'Import from Blender',
    'Animaciones personalizadas': 'Custom animations',
    'Abre un archivo .blend o una animación enviada desde Blender.': 'Open a .blend file or an animation sent from Blender.',
    'Arrastra la animación a la línea de tiempo para usarla en la canción.': 'Drag the animation onto the timeline to use it in the song.',
    'Animación guardada en Animaciones personalizadas.': 'Animation saved to Custom animations.',
    'Escena importada en el cabezal actual.': 'Scene imported at the current playhead.',
    'Importando…': 'Importing…',
    'Elegir Blender': 'Choose Blender',
    'Archivos de Blender (*.blend);;Animación enviada desde Blender (salida.npz)': 'Blender files (*.blend);;Animation sent from Blender (salida.npz)',
    'No se pudo importar el archivo de Blender.': 'Could not import the Blender file.',
    'El archivo no contiene modelos, cámaras ni animaciones compatibles.': 'The file has no compatible models, cameras or animations.',
    'Ahora: %s': 'Now: %s',
    '🎤   Canción oficial o importada…': '🎤   Official or imported song…',
    'Canción oficial o importada': 'Official or imported song',
    'Todos los juegos': 'All games',
    'Ultimate Edition ya no tiene esta canción importada.': 'Ultimate Edition no longer has this imported song.',
    'Cerrá el juego si está abierto y entrá de nuevo: es la misma canción, con su audio original.': 'Close the game if it is open and start it again: it is the same song, with its original audio.',
    '🎸   Crear Performance para Ultimate Edition': '🎸   Create Performance for Ultimate Edition',
    'Elegí la carpeta donde guardar la canción': 'Choose the folder to save the song in',
    'En esa carpeta ya está esta canción. ¿Reemplazarla?': 'This song is already in that folder. Replace it?',
    'Para verla en el juego, copiá esa carpeta a la carpeta Mods de Ultimate Edition.': 'To see it in the game, copy that folder to the Ultimate Edition Mods folder.',
    'Te pregunta en qué carpeta guardar la canción. Si elegís la del juego (la que tiene GHWoRRecomp.exe), va como contenido descargable.': 'Asks which folder to save the song in. If you choose the game folder (the one with GHWoRRecomp.exe), it goes as downloadable content.',
    'Escenas de video: %d. Se ven en la versión de Ultimate Edition que las carga.': 'Video scenes: %d. They show in the Ultimate Edition version that loads them.',
    '<h1>¿Dónde está tu GHWoR Ultimate Edition?</h1>': '<h1>Where is your GHWoR Ultimate Edition?</h1>',
    'Personajes, instrumentos, escenarios, cámaras, animaciones y luces se leen de ahí. La elegís una vez y queda guardada.': 'Characters, instruments, venues, cameras, animations and lights are read from it. You choose it once and it is remembered.',
    'Copias encontradas en tus discos:': 'Copies found on your drives:',
    'Buscando en tus discos…': 'Searching your drives…',
    'No la encontré sola: elegí la carpeta con «Elegir otra carpeta…».': 'I could not find it: choose the folder with «Choose another folder…».',
    '📁   Elegir otra carpeta…': '📁   Choose another folder…',
    '📁   Carpeta del juego…': '📁   Game folder…',
    'Usar esta copia': 'Use this copy',
    'Seguir sin el juego': 'Continue without the game',
    'Solo se puede crear charts.': 'Only charts can be created.',
    'Carpeta Mods (opcional):': 'Mods folder (optional):',
    'Carpeta Mods': 'Mods folder',
    'Cambiar…': 'Change…',
    'Personajes: %d  ·  Escenarios: %d  ·  Canciones: %d': 'Characters: %d  ·  Venues: %d  ·  Songs: %d',
    'Animaciones también de: %s': 'Animations also from: %s',
    'No se pudo leer esta copia: %s': 'This copy could not be read: %s',
    'Carpeta de Warriors of Rock (la del juego, la de Ultimate Edition o la que tiene todos tus Guitar Hero)': 'Warriors of Rock folder (the game, Ultimate Edition, or the one with all your Guitar Hero games)',
    'En esa carpeta no está Warriors of Rock (falta data/compressed/ZONES o data/pak/archive).': 'Warriors of Rock is not in that folder (data/compressed/ZONES or data/pak/archive is missing).',
    '¿Para qué juego exportás la canción?': 'Which game are you exporting the song for?',
    'Carpeta con los customs a pasar (una canción, un grupo o la carpeta Music entera)': 'Folder with the customs to convert (one song, a group or the whole Music folder)',
    'Pasando %d canciones a Ultimate Edition…': 'Converting %d songs to Ultimate Edition…',
    '🎸  Exportar para Ultimate Edition…': '🎸  Export for Ultimate Edition…',
    'Exportando para Ultimate Edition…': 'Exporting for Ultimate Edition…',
    'Carpeta de GHWoR: Ultimate Edition (la que tiene GHWoRRecomp.exe)': 'Folder of GHWoR: Ultimate Edition (the one with GHWoRRecomp.exe)',
    '🎤  Exportar para Stage Tour…': '🎤  Export for Stage Tour…',
    'Carpeta de canciones de Stage Tour Enhanced (Stage Tour\\CustomSongs)': 'Stage Tour Enhanced songs folder (Stage Tour\\CustomSongs)',
    'Exportando para Stage Tour…': 'Exporting for Stage Tour…',
    'Canción para Stage Tour exportada en': 'Song for Stage Tour exported to',
    'Chart: ': 'Chart: ',
    'el original de la canción': "the song's original",
    'armado desde el chart de WoR': 'built from the WoR chart',
    'Audio: ': 'Audio: ',
    'Stage Tour arma sus propias cámaras, luces y animaciones: la performance del Studio no viaja.': "Stage Tour builds its own cameras, lights and animations: the Studio's performance is not carried over.",
    'Carpeta de una canción de Clone Hero, de Stage Tour (extraída: song.json + chart.stct) o de un custom ya convertido': 'Folder of a Clone Hero song, a Stage Tour song (extracted: song.json + chart.stct) or an already converted custom',
    'En esa carpeta no hay una canción de Clone Hero (song.ini + notes.mid o notes.chart), de Stage Tour (song.json + chart.stct + audio.native) ni un custom ya convertido (song.ini + Content).': 'That folder has no Clone Hero song (song.ini + notes.mid or notes.chart), no Stage Tour song (song.json + chart.stct + audio.native) and no already converted custom (song.ini + Content).',
    'No encuentro Stage Tour instalado (hace falta su fmodstudio.dll para leer el audio).': 'Stage Tour is not installed (its fmodstudio.dll is needed to read the audio).',
    '<h1>%s</h1><p style="color:#8d93a5">¿Para qué juego querés crear la performance?</p>': '<h1>%s</h1><p style="color:#8d93a5">Which game do you want to create the performance for?</p>',
    '🎸   Crear Performance para GHWoR': '🎸   Create Performance for GHWoR',
    'Carpeta de Guitar Hero World Tour: Definitive Edition (la que tiene DATA)': 'Guitar Hero World Tour: Definitive Edition folder (the one with DATA)',
    'Juegos de loops: %s': 'Loop sets: %s',
    'Clips, loops y cámaras de clip son los del juego instalado.': 'Clips, loops and clip cameras come from your installed game.',
    'Tomas de cámara: %d · clips de banda: %d · animaciones: %d': 'Camera shots: %d · band clips: %d · animations: %d',
    'Pasan: chart, voces y letras, luces, público, audio, cámaras y animaciones de la banda.': 'Carried over: chart, vocals and lyrics, lights, crowd, audio, cameras and band animations.',
    ' (cantante, guitarrista y bajista)': ' (singer, guitarist and bassist)',
    ' (en el juego tampoco).': ' (not in the game either).',
    ' (en el juego tampoco): tapalo con una cámara o elegí otro momento': ' (not in the game either): cover it with a camera or pick another moment',
    ' (hace falta ffmpeg en el PATH)': ' (ffmpeg must be in the PATH)',
    ' (la repite el juego)': ' (the game repeats it)',
    ' (por el paquete)': ' (by package)',
    ' [cámara]': ' [camera]',
    ' de World Tour (cantante y guitarrista)': ' from World Tour (singer and guitarist)',
    ' · NO SIRVE ACÁ: es cámara de momento de banda; en el juego solo se ve mientras corre un momento o un clip': ' · NOT USABLE HERE: it is a band moment camera; in the game it only shows while a moment or clip is running',
    ' · NO SIRVE ACÁ: este escenario no tiene esa cámara; en el juego no se ve': ' · NOT USABLE HERE: this venue does not have that camera; it does not show in the game',
    ' · NO SIRVE ACÁ: la animación del músico no trae esta cámara; en el juego no se ve': " · NOT USABLE HERE: the musician's animation does not include this camera; it does not show in the game",
    ' · OJO: acá no corre un momento con esa cámara, en el juego no se ve': ' · WARNING: no moment with that camera runs here, it does not show in the game',
    ' · TUS CORTES TAPAN SUS CÁMARAS: clic derecho > Que lo filmen sus cámaras': ' · YOUR CUTS COVER ITS CAMERAS: right click > Let its cameras film it',
    ' · cae en un momento: con clic derecho podés usar una cámara del momento': ' · falls inside a moment: right click to use one of the moment cameras',
    ' · loops de banda: ': ' · band loops: ',
    ' · sigue la animación de cámara del loop del músico': " · follows the camera animation of the musician's loop",
    '%d clips de cámara con animación puestos. Exportá para llevarlos al juego.': '%d animated camera clips placed. Export to take them to the game.',
    '%d elementos copiados. Ctrl+V los pega en el cabezal.': '%d items copied. Ctrl+V pastes them at the playhead.',
    '%d elementos seleccionados · Ctrl+C copiar · Ctrl+X cortar · Ctrl+D duplicar · Supr borrar · arrastrá para moverlos juntos': '%d items selected · Ctrl+C copy · Ctrl+X cut · Ctrl+D duplicate · Del delete · drag to move them together',
    '%s\nPaquete: %s\n%d cuadros (%.2f s) · %d huesos con rotación · %d con traslación': '%s\nPackage: %s\n%d frames (%.2f s) · %d bones with rotation · %d with translation',
    '%s sigue con su parte %s más (no tapa tus cámaras)': '%s keeps going with its part %s more (does not cover your cameras)',
    '%s | cuadro %d / %d | %d huesos con rotación': '%s | frame %d / %d | %d bones with rotation',
    '&Edición': '&Edit',
    '1) Elegí una cámara nativa como base (el recorrido y el giro vienen de ahí):': '1) Pick a native camera as the base (path and rotation come from it):',
    '3D · simulación de cámara': '3D · camera simulation',
    '3D · libre (orbitar)': '3D · free (orbit)',
    '<h1>GHWoR UE Animation Studio</h1><p style="color:#8d93a5">Abrí una canción de Rock Band 3 (CON / LIVE), una de Clone Hero o un custom que ya convertiste, para modificarla o crear un custom para Warriors of Rock:<br>cámaras, animaciones de banda, luces, lipsync y chart en una línea de tiempo.</p>':
        '<h1>GHWoR UE Animation Studio</h1><p style="color:#8d93a5">Open a Rock Band 3 song (CON / LIVE), a Clone Hero song or a custom you already converted, to edit it or create a custom for Warriors of Rock:<br>cameras, band animations, lights, lipsync and chart on a timeline.</p>',
    '<p style="color:#8d93a5">Recientes · doble clic para abrir</p>': '<p style="color:#8d93a5">Recent · double click to open</p>',
    '<span style="color:#8d93a5">Un clic lo muestra · doble clic lo pone en el cabezal · también se arrastra.</span>': '<span style="color:#8d93a5">One click previews it · double click places it at the playhead · it can also be dragged.</span>',
    'ACÁ NO SIRVE: ': 'NOT USABLE HERE: ',
    'ANIMACIÓN de %s, de Rock Band 3: viaja adentro de la canción. No cambia la cámara.': '%s ANIMATION, from Rock Band 3: it travels inside the song. Does not change the camera.',
    'ANIMACIÓN de %s, de World Tour: viaja adentro de la canción. No cambia la cámara.': '%s ANIMATION, from World Tour: it travels inside the song. Does not change the camera.',
    'ANIMACIÓN de %s: se repite hasta la siguiente de esa fila. No cambia la cámara.': '%s ANIMATION: repeats until the next one in that row. Does not change the camera.',
    'Abriendo la canción…': 'Opening the song…',
    'Abrir .ska': 'Open .ska', 'Abrir .ska…': 'Open .ska…',
    'Abrir canción de Rock Band 3…': 'Open Rock Band 3 song…',
    'Abrir en el editor de línea de tiempo…': 'Open in the timeline editor…',
    'Abrir proyecto': 'Open project', 'Abrir proyecto…': 'Open project…',
    'Abrí la biblioteca de animaciones y una animación primero': 'Open the animation library and an animation first',
    'Agregar a un pak de canción…': 'Add to a song pak…',
    'Al exportar, los cortes de cámara cercanos (Guitarist_CloseUp, Singer_CloseUp...) van como cámara fija con la toma EXACTA que ves en el Studio, en vez de dejar que el juego elija otra entre varias.':
        'When exporting, close camera cuts (Guitarist_CloseUp, Singer_CloseUp...) go as a fixed camera with the EXACT shot you see in the Studio, instead of letting the game pick another one.',
    'Al momento lo filman sus cámaras.': 'The moment is filmed by its own cameras.',
    'Animación WoR (*.ska.xen *.ska)': 'WoR animation (*.ska.xen *.ska)',
    'Animación agregada a la canción.\nClave: %08x\nRespaldo: %s\nUsala desde un evento de cuerpo (band_playclip) de esa canción.': 'Animation added to the song.\nKey: %08x\nBackup: %s\nUse it from a body event (band_playclip) of that song.',
    'Animación de cámara (%d huesos): se muestra solo su información': 'Camera animation (%d bones): only its info is shown',
    'Animación nueva': 'New animation', 'Animación sin nombre (%08x)': 'Unnamed animation (%08x)',
    'Animación: %s · inicio %.2f s': 'Animation: %s · start %.2f s',
    'Apunta a un músico (el que le asignes)': 'Aims at a musician (the one you assign)',
    'Audio (Canción)': 'Audio (Song)', 'Automatización  ·  Intensidad de luces': 'Automation  ·  Light intensity',
    'Bajista (Animación)': 'Bassist (Animation)', 'Batería (chart)': 'Drums (chart)', 'Baño de luz': 'Light wash',
    'Biblioteca de animaciones': 'Animation library', 'Biblioteca: %d animaciones de %d juegos': 'Library: %d animations from %d games',
    'Borrar\tSupr': 'Delete\tDel', 'Borrar clave': 'Delete key', 'Borrar toda la lista': 'Clear the whole list',
    'Borrar toda la lista de recientes? (los archivos no se tocan)': 'Clear the whole recent list? (files are not touched)',
    'Cambiar cámara a': 'Change camera to', 'Cambio de cuadro (variante)': 'Frame change (variant)',
    'Canción abierta': 'Song opened', 'Canción de Rock Band 3 (paquete CON)': 'Rock Band 3 song (CON package)',
    'Canción: archivo de Rock Band 3 (CON / LIVE), o el song.ini de una de Clone Hero o de un custom ya convertido': 'Song: Rock Band 3 file (CON / LIVE), or the song.ini of a Clone Hero song or an already converted custom',
    'Cantante con guitarra': 'Singer with guitar', 'Cantante con guitarra: %s (%s)': 'Singer with guitar: %s (%s)',
    'Carpeta de GHWoR Ultimate Edition': 'GHWoR Ultimate Edition folder',
    'Carpeta con los juegos originales (la que tiene "Guitar Hero - Warriors of Rock")': 'Folder with the original games (the one containing "Guitar Hero - Warriors of Rock")',
    'Carpeta de destino': 'Destination folder', 'Carpeta de destino (la carpeta de Mods donde va la canción)': 'Destination folder (the Mods folder where the song goes)',
    'Carpeta de los juegos originales…': 'Original games folder…',
    'Carpeta de una canción de Clone Hero o de un custom ya convertido (la que tiene song.ini)': 'Folder of a Clone Hero song or an already converted custom (the one with song.ini)',
    'Carpeta donde crear el custom (por ejemplo Mods)': 'Folder to create the custom in (for example Mods)',
    'Cerrá la prueba abierta antes de compilar otra.': 'Close the open test before building another one.',
    'Cerrá la prueba en WoR antes de cerrar el Studio.': 'Close the WoR test before closing the Studio.',
    'Chart de WoR (*.note)': 'WoR chart (*.note)', 'Chart: listo. Cámaras: %d cortes. Eventos de banda: %d.': 'Chart: ready. Cameras: %d cuts. Band events: %d.',
    'Clips de World Tour': 'World Tour clips', 'Color de los focos': 'Spotlight color',
    'Compila la performance actual y abre WoR con una copia de prueba.': 'Builds the current performance and opens WoR with a test copy.',
    'Compilando la prueba en WoR…': 'Building the WoR test…',
    'Copiar\tCtrl+C': 'Copy\tCtrl+C', 'Copiar pose': 'Copy pose', 'Cortar\tCtrl+X': 'Cut\tCtrl+X',
    'Corte de cámara de la sala. No cambia lo que hacen los músicos. La toma depende de la sala y del segundo donde la pongas: se ve la que saldría en el cabezal.':
        'Venue camera cut. Does not change what the musicians do. The shot depends on the venue and the second where you put it: you see the one at the playhead.',
    'Cortes de escenario añadidos en huecos del PERF': 'Stage cuts added in PERF gaps',
    'Crear custom de WoR con esta canción…': 'Create a WoR custom with this song…', 'Cuadros de luces': 'Light frames',
    'CÁMARA + ANIMACIÓN: durante %.1f s el %s deja su animación y hace «%s», filmado por esta cámara.': 'CAMERA + ANIMATION: for %.1f s the %s leaves its animation and does «%s», filmed by this camera.',
    'Cámara %08x · %.1f s · %d claves de posición. Los ejes son los de la cámara nativa; probalos en el juego y ajustá.': 'Camera %08x · %.1f s · %d position keys. Axes are those of the native camera; test them in the game and adjust.',
    'Cámara %d': 'Camera %d', 'Cámara %s%s': 'Camera %s%s', 'Cámara con animación': 'Animated camera',
    'Cámara de otro clip, sin animación propia: sigue a %s y reinicia desde el principio la animación que tenga en ese momento.': 'Camera from another clip, without its own animation: follows %s and restarts from the beginning whatever animation it has at that moment.',
    'Cámara propia': 'Custom camera', 'Cámara propia: %s · inicio %.2f s · largo %.2f s · clic derecho para ajustarla': 'Custom camera: %s · start %.2f s · length %.2f s · right click to adjust it',
    'Cámara: ': 'Camera: ', 'Cámara: %s · inicio %.2f s · largo %.2f s': 'Camera: %s · start %.2f s · length %.2f s',
    'Cámaras (Dirección)': 'Cameras (Direction)', 'Cámaras (≤3 huesos)': 'Cameras (≤3 bones)', 'Cámaras, luces y secciones (%d)': 'Cameras, lights and sections (%d)',
    'Cámaras: ': 'Cameras: ', 'Cómo se usa': 'How to use', 'Desplazar Y (m)': 'Offset Y (m)', 'Dividir en el cabezal': 'Split at the playhead',
    'Doble clic en una animación para abrirla': 'Double click an animation to open it', 'Duplicar a continuación\tCtrl+D': 'Duplicate after\tCtrl+D',
    'Duración /2': 'Duration /2', 'Duración x2': 'Duration x2', 'Duración: ': 'Duration: ', 'Editar cámara propia…': 'Edit custom camera…',
    'Editor de canción — %s': 'Song editor — %s', 'El PAK supera el límite de tamaño del exportador.': 'The PAK exceeds the exporter size limit.',
    'Elegí el mismo personaje (o uno del mismo sexo) que usás en el juego: los loops de hombre y de mujer son distintos.': 'Pick the same character (or one of the same gender) you use in the game: male and female loops are different.',
    'Elegí el pak de la canción (a<id>_song.pak.xen)': "Pick the song's pak (a<id>_song.pak.xen)", 'Elegí esta canción y el mismo escenario en WoR': 'Pick this song and the same venue in WoR',
    'Elegí primero una cámara base de la lista.': 'Pick a base camera from the list first.',
    'En esa carpeta no hay una canción de Clone Hero (song.ini + notes.mid o notes.chart) ni un custom ya convertido (song.ini + Content).': 'That folder has no Clone Hero song (song.ini + notes.mid or notes.chart) nor an already converted custom (song.ini + Content).',
    'Escenario (cámara del lugar)': 'Stage (venue camera)', 'Escenario, público y efectos': 'Stage, crowd and effects',
    'Ese proyecto es de otra cancion. Abri primero la cancion del proyecto y despues el proyecto.': "That project belongs to another song. Open the project's song first and then the project.",
    'Este efecto solo se ve en el juego: la vista del Studio no lo dibuja.': 'This effect only shows in the game: the Studio view does not draw it.',
    'Exportando el custom…': 'Exporting the custom…', 'Exportar .ska': 'Export .ska', 'Exportar .ska para WoR…': 'Export .ska for WoR…',
    'Exportar chart como .note de WoR…': 'Export chart as WoR .note…', 'Exportar…': 'Export…', 'Extraer todo a una carpeta…': 'Extract all to a folder…', 'Extraído en %s': 'Extracted to %s',
    'Falló ModKit. Registro:\n': 'ModKit failed. Log:\n', 'Falló la compilación de prueba': 'The test build failed',
    'Falta el runtime de prueba, su configuración, ModKit o Python.': 'The test runtime, its configuration, ModKit or Python is missing.',
    'Fijar cámaras cercanas': 'Lock close cameras', 'Focos de los músicos': 'Musician spotlights', 'Girar Y (°)': 'Rotate Y (°)',
    'Guardar audio': 'Save audio', 'Guardar chart': 'Save chart', 'Guardar proyecto': 'Save project', 'Guardar proyecto…': 'Save project…',
    'Guitarrista (Animación)': 'Guitarist (Animation)', 'Hacé clic en cualquier elemento para ver qué hace.': 'Click any item to see what it does.',
    'Hay cambios sin exportar en esta canción.': 'This song has unexported changes.', 'Hay cambios sin guardar. ¿Descartarlos?': 'There are unsaved changes. Discard them?',
    'Hay una copia automatica de esta cancion del %s (por si el Studio se cerro o se colgo). Recuperarla?': 'There is an automatic copy of this song from %s (in case the Studio closed or hung). Recover it?',
    'Huesos y pose': 'Bones and pose', 'Imán a los beats': 'Snap to beats',
    'La vista 3D no pudo dibujar el escenario:\n%s': 'The 3D view could not draw the venue:\n%s',
    'Las tomas lejanas, del escenario, del público o del bajista no se pueden fijar: las sigue eligiendo el juego.': 'Far, stage, crowd or bassist shots cannot be locked: the game keeps choosing them.',
    'Loops sustituidos por el límite de precarga por músico': 'Loops replaced due to the per-musician preload limit',
    'Los ejes son los de la cámara nativa: probalos en el juego y ajustá. Verde = inicio, rojo = fin.': 'Axes are those of the native camera: test them in the game and adjust. Green = start, red = end.',
    'Luces y niebla': 'Lights and fog', 'Luz: %s (nota %d) · inicio %.2f s · duración %d ms': 'Light: %s (note %d) · start %.2f s · duration %d ms',
    'MOMENTO: %s hacen este clip a la vez durante %.1f s. %s': 'MOMENT: %s do this clip together for %.1f s. %s',
    'Mano batería (no usada por WoR)': 'Drum hand (not used by WoR)',
    'Marcala solo si las animaciones del cantante llevan guitarra: se muestra en esta canción y queda oculta en las demás (mod "Cantante con guitarra")': "Check it only if the singer's animations carry a guitar: it shows in this song and stays hidden in the others (mod \"Cantante con guitarra\")",
    'Mezcla de la canción': 'Song mix', 'Mezcla: la del escenario': 'Mix: the venue one', 'Modelo de Judy': 'Judy model',
    'Momento de banda: %s (%s) · %s · %.1f s': 'Band moment: %s (%s) · %s · %.1f s', 'Momentos de banda': 'Band moments',
    'Mostrar de nuevo la toma del momento cortada acá': 'Show again the moment shot cut here', 'Mostrar de nuevo todas las tomas de este momento': 'Show again all shots of this moment',
    'Mostrar también huesos auxiliares': 'Also show helper bones',
    'NO SIRVE: el juego no puede usar esta cámara (sin animación compatible o fuera del escenario)': 'NOT USABLE: the game cannot use this camera (no compatible animation or off the stage)',
    'No cambia la cámara.': 'Does not change the camera.', 'No encuentro el archivo de esa cámara (carpeta de juegos originales).': "Can't find that camera's file (original games folder).",
    'No encuentro los juegos originales en la ruta del índice.\nElegí la carpeta que contiene las carpetas de cada juego (la que tiene "Guitar Hero 5", "Band Hero"…).': 'Can\'t find the original games in the index path.\nPick the folder that contains each game\'s folder (the one with "Guitar Hero 5", "Band Hero"…).',
    'No hay cámaras revisadas disponibles (falta data\\camaras_seguras.pkl o la carpeta de juegos).': 'No checked cameras available (data\\camaras_seguras.pkl or the games folder is missing).',
    'No se detectaron pares simétricos': 'No symmetric pairs detected', 'No se encontró la copia de prueba de WoR.': 'The WoR test copy was not found.',
    'No se pudo abrir el editor: %r': 'Could not open the editor: %r', 'No se pudo abrir la canción:': 'Could not open the song:', 'No se pudo abrir: %s': 'Could not open: %s',
    'No se pudo actualizar el mod: %r': 'Could not update the mod: %r', 'No se pudo guardar: %s': 'Could not save: %s', 'No se pudo iniciar la vista 3D: %s': 'Could not start the 3D view: %s',
    'Abriendo la vista 3D…': 'Opening the 3D view…', 'No se pudieron leer los personajes del juego:': "Could not read the game's characters:",
    'No se pudo leer el catálogo de cámaras': 'Could not read the camera catalog',
    'No se pudo leer esta animación (formato no soportado todavía):\n%r': 'Could not read this animation (format not supported yet):\n%r', 'No se pudo preparar el audio: ': 'Could not prepare the audio: ',
    'Nombre de la animación (se usa para calcular la clave):': 'Animation name (used to compute the key):', 'Nombre de la animación dentro de la canción (clave):': 'Animation name inside the song (key):',
    'Normalmente va apagado: con el mod Camaras del Studio el juego ya elige la misma toma, y una camara fija no sigue al musico.': 'Normally off: with the Studio Cameras mod the game already picks the same shot, and a fixed camera does not follow the musician.',
    'Nueva animación': 'New animation', 'Objetivo sin identificar': 'Unidentified target',
    'Ocultar desde acá hasta el final de la toma': 'Hide from here to the end of the shot', 'Ocultar desde el inicio de la toma hasta acá': 'Hide from the start of the shot to here', 'Ocultar esta toma': 'Hide this shot',
    'Parámetro 87: apagar': 'Parameter 87: off', 'Parámetro 88: encender': 'Parameter 88: on', 'Pegar aquí\tCtrl+V': 'Paste here\tCtrl+V', 'Pegar pose': 'Paste pose',
    'Pirotecnia genérica': 'Generic pyro', 'Plano general (no apunta a un músico)': 'Wide shot (does not aim at a musician)', 'Poner clave aquí': 'Set key here',
    'Probar con el motor de WoR': 'Test with the WoR engine', 'Proyecto de animación (*.ghanim)': 'Animation project (*.ghanim)', 'Prueba de WoR cerrada': 'WoR test closed',
    'Que lo filmen sus cámaras': 'Let its cameras film it', 'Quitar de la lista los seleccionados  (Supr)': 'Remove selected from the list  (Del)', 'Quitar el color forzado': 'Remove forced color',
    'Quitar la selección\tEsc': 'Clear selection\tEsc', 'Regenerando cámaras y animaciones…': 'Regenerating cameras and animations…',
    'Resumen: %d compases · %d secciones · %d notas de voz · %d frases · %d letras · %d fills de batería. Carriles de batería sin verificar en el juego.': 'Summary: %d bars · %d sections · %d vocal notes · %d phrases · %d lyrics · %d drum fills. Drum lanes not verified in the game.',
    'Rotación del hueso en este cuadro (grados, sobre el reposo)': 'Bone rotation in this frame (degrees, over rest)',
    'Se van a poner clips de cámara con animación%s repartidos por toda la canción.\n\nSe reemplazan los clips de cámara con animación que ya tengas. Se puede deshacer. ¿Seguir?': 'Animated camera clips%s will be placed across the whole song.\n\nAny animated camera clips you already have will be replaced. It can be undone. Continue?',
    'Se ve aplicada en la escena.': 'Shown applied in the scene.',
    'Si en tu juego la imagen llega más tarde que la música, poné cuántos ms: al reproducir, el Studio la atrasa igual. Normalmente 0.': 'If in your game the picture arrives later than the music, enter how many ms: on playback the Studio delays it the same. Normally 0.',
    'Si seguís sin exportar, se pierden.': 'If you continue without exporting, they are lost.',
    'Sigue tapado por una cámara propia que pusiste encima: movela o borrala.': 'Still covered by a custom camera you put on top: move or delete it.',
    'Siguiente cuadro de luces': 'Next light frame', 'Sin audio en el editor: %s': 'No audio in the editor: %s', 'Sin cámara del juego activa: vista libre': 'No active game camera: free view',
    'Tempo: <b>%g BPM</b> &nbsp; Compás: <b>4/4</b>': 'Tempo: <b>%g BPM</b> &nbsp; Time: <b>4/4</b>', 'Tiempo de mezcla entre cuadros': 'Blend time between frames',
    'Toda la banda': 'Whole band', 'Todos los archivos (*)': 'All files (*)', 'Toma del momento (%d de %d)': 'Moment shot (%d of %d)', 'Toma única': 'Single shot',
    'Tomas sin animación de cuerpo compatible': 'Shots without a compatible body animation', 'Trae %d cámara(s) propia(s), que se ven en ese orden.': 'It brings %d camera(s) of its own, shown in that order.',
    'Usar una cámara del momento': 'Use a moment camera',
    'Vista libre · arrastrá para orbitar, rueda para acercar, botón derecho para desplazar': 'Free view · drag to orbit, wheel to zoom, right button to pan',
    'Vista previa de escena': 'Scene preview', 'Vista previa de la animación, de frente (no es una cámara del juego)': 'Animation preview, from the front (not a game camera)',
    'Vista previa del momento (no cambia la cámara)': 'Moment preview (does not change the camera)', 'Vista previa: cámara con animación': 'Preview: animated camera',
    'Vocalista (Animación)': 'Vocalist (Animation)', 'Zoom: de toda la canción a milisegundos (también Ctrl + rueda sobre la línea)': 'Zoom: from the whole song to milliseconds (also Ctrl + wheel on the timeline)',
    'animación (vista previa): ': 'animation (preview): ', 'clip de cámara: ': 'camera clip: ', 'cámara %d del momento': 'moment camera %d',
    'cámara con animación (vista previa): ': 'animated camera (preview): ', 'cámara propia: ': 'custom camera: ', 'el cantante deja su animación': 'the singer leaves their animation',
    'el mod está apagado: no se ve en el juego hasta prenderlo': 'the mod is off: it does not show in the game until enabled',
    'ese músico no tiene una animación compatible en el cabezal.': 'that musician has no compatible animation at the playhead.',
    'la mano izquierda del bajista no llega al mástil': "the bassist's left hand does not reach the neck", 'la mano izquierda del guitarrista no llega al mástil': "the guitarist's left hand does not reach the neck",
    'momento %s · cámara %d de %d': 'moment %s · camera %d of %d', 'momento (vista previa): no cambia la cámara': 'moment (preview): does not change the camera',
    'quien canta deja su animación': 'whoever sings leaves their animation', 'se aplica al abrir el juego': 'applied when the game opens', 'sin cámara': 'no camera', 'sin título': 'untitled',
    '↶  Deshacer': '↶  Undo', '■ Detener': '■ Stop', '▶ Reproducir': '▶ Play', '♪  Canción:  %s': '♪  Song:  %s',
    '💾  Exportar…': '💾  Export…', '📁   Abrir carpeta: Clone Hero o custom ya convertido…': '📁   Open folder: Clone Hero or already converted custom…',
    '📁  Guardar proyecto': '📁  Save project', '📂   Abrir archivo de Rock Band 3…': '📂   Open Rock Band 3 file…', '📂  Abrir proyecto': '📂  Open project', '📂  Abrir…': '📂  Open…',
    'Buscar: "bh cantante dance", "ghm bajista"…': 'Search: "bh singer dance", "ghm bassist"…', 'Retraso del juego': 'Game delay', 'Velocidad': 'Speed',
    'Regenerar': 'Regenerate', 'Biblioteca': 'Library', 'Texturas': 'Textures', 'Secciones': 'Sections', 'Lipsync (cara)': 'Lipsync (face)', 'Luces WoR': 'WoR lights',
    'Guitarra (chart)': 'Guitar (chart)', 'Bajo (chart)': 'Bass (chart)', 'Voz (chart)': 'Vocals (chart)', 'Idioma': 'Language',
    'El idioma se aplica la próxima vez que abras el Studio.': 'The language is applied the next time you open the Studio.',
    # Custom Song Chart
    'Mástil:': 'Highway:',
    'Mástiles de Warriors of Rock, leídos del juego instalado': 'Warriors of Rock highways, read from your installed game',
    'Liso (sin textura)': 'Plain (no texture)',
    'Vista de juego al reproducir': 'Game view while playing',
    'Mientras suena, el carril se ve como en Guitar Hero: las notas vienen hacia la línea de golpe.': 'While playing, the highway looks like in Guitar Hero: the notes come toward the strike line.',
    'Canciones': 'Songs',
    '🎵  Elegir audio(s)…': '🎵  Choose audio file(s)…',
    '📂  Abrir chart…': '📂  Open chart…',
    'Sin audio': 'No audio',
    '🔄  Sincronizar de nuevo': '🔄  Sync again',
    'Tempo:': 'Tempo:',
    'Usar BPM fijo': 'Use fixed BPM',
    'Un solo tempo para toda la canción (canciones grabadas con click). El primer pulso queda donde está.': 'One tempo for the whole song (songs recorded to a click). The first beat stays where it is.',
    'Dos pulsos por cada uno: el detector tomó la mitad del tempo': 'Two beats for each one: the detector took half the tempo',
    'Un pulso cada dos: el detector tomó el doble del tempo': 'One beat every two: the detector took double the tempo',
    'Medio tiempo': 'Half beat',
    'Corre la grilla medio pulso: el detector enganchó el contratiempo': 'Shifts the grid half a beat: the detector locked onto the offbeat',
    '◀ 10 ms': '◀ 10 ms',
    '10 ms ▶': '10 ms ▶',
    'Adelanta toda la grilla 10 ms': 'Moves the whole grid 10 ms earlier',
    'Atrasa toda la grilla 10 ms': 'Moves the whole grid 10 ms later',
    'El 1 ◀': 'Beat 1 ◀',
    'El 1 ▶': 'Beat 1 ▶',
    'El 1 del compás un pulso antes': 'Beat 1 of the measure one beat earlier',
    'El 1 del compás un pulso después': 'Beat 1 of the measure one beat later',
    'Compás:': 'Time signature:',
    'Metrónomo': 'Metronome',
    'Se escucha un click en cada pulso de la grilla: si coincide con la batería, el tempo está bien.': 'A click plays on every grid beat: if it matches the drums, the tempo is right.',
    'Instrumento:': 'Instrument:',
    'Dificultad:': 'Difficulty:',
    'Grilla:': 'Grid:',
    'Guitarra': 'Guitar',
    'Bajo': 'Bass',
    'Ritmo': 'Rhythm',
    'Teclado': 'Keys',
    'Batería': 'Drums',
    'Experto': 'Expert',
    'Difícil': 'Hard',
    'Medio': 'Medium',
    'Fácil': 'Easy',
    '▶ / ⏸  Reproducir': '▶ / ⏸  Play',
    'Sección aquí…': 'Section here…',
    'Marca una sección (Intro, Verso, Estribillo…) en la línea de reproducción': 'Marks a section (Intro, Verse, Chorus…) at the playback line',
    'Star power…': 'Star power…',
    'Frase de star power desde la línea de reproducción, la cantidad de compases que elijas': 'Star power phrase from the playback line, as many measures as you choose',
    'Copiar a otra dificultad…': 'Copy to another difficulty…',
    'Deshacer': 'Undo',
    'Rehacer': 'Redo',
    'Datos de la canción': 'Song info',
    'Nombre': 'Name',
    'Artista': 'Artist',
    'Álbum': 'Album',
    'Año': 'Year',
    'Género': 'Genre',
    'Charter': 'Charter',
    '💾  Guardar canción (Clone Hero)…': '💾  Save song (Clone Hero)…',
    '🎬  Abrir en el Studio': '🎬  Open in the Studio',
    'Guarda y abre la canción en el editor de performance (cámaras, banda, luces) para exportarla al juego.': 'Saves and opens the song in the performance editor (cameras, band, lights) to export it to the game.',
    '<b>Cómo se cartea</b><br>Clic: poner / sacar nota<br>Arrastrar a la derecha: nota larga<br>Shift+clic (batería): platillo<br>Alt+clic (batería): acento → fantasma → normal<br>A / G: acento / fantasma en las elegidas<br>Arrastrar una de batería: redoble<br>Teclas 1-5: nota en la línea roja (6 = abierta / bombo)<br>Espacio: reproducir · ←→: un paso de grilla<br>Rueda: moverse · Ctrl+rueda: zoom<br><br><b>Tempo</b><br>Al elegir el audio se sincroniza solo. Prendé el metrónomo y escuchá: si el click no cae con la batería, usá x2 / ÷2 / Medio tiempo o corré la grilla de a 10 ms.': '<b>How to chart</b><br>Click: add / remove note<br>Drag right: sustain<br>Shift+click (drums): cymbal<br>Alt+click (drums): accent → ghost → normal<br>A / G: accent / ghost on the selected notes<br>Drag a drum note: drum roll<br>Keys 1-5: note at the red line (6 = open / kick)<br>Space: play · ←→: one grid step<br>Wheel: scroll · Ctrl+wheel: zoom<br><br><b>Tempo</b><br>Choosing the audio syncs it automatically. Turn on the metronome and listen: if the click does not land with the drums, use x2 / ÷2 / Half beat or move the grid 10 ms at a time.',
    'Audio de la canción (uno, o varios: pistas separadas de la misma canción)': 'Song audio (one, or several: separate tracks of the same song)',
    'Audio': 'Audio',
    '¿Qué es «%s»?': 'What is «%s»?',
    'Canción (todo junto)': 'Song (full mix)',
    'Voz': 'Vocals',
    'Público': 'Crowd',
    'Primero elegí el audio.': 'Choose the audio first.',
    'Sincronizando el tempo con el audio…': 'Syncing the tempo to the audio…',
    'Preparando el audio para escuchar…': 'Preparing the audio for playback…',
    'No se pudo analizar el audio:\n\n%s': 'Could not analyze the audio:\n\n%s',
    'Sección': 'Section',
    'Nombre de la sección (Intro, Verso 1, Estribillo…):': 'Section name (Intro, Verse 1, Chorus…):',
    'Compases de star power desde la línea roja (0 = sacar el que está ahí):': 'Star power measures from the red line (0 = remove the one there):',
    'Copiar': 'Copy',
    'Copiar las notas de %s a:': 'Copy the notes from %s to:',
    'Copiado. Ahora podés sacarle notas para que quede más fácil.': 'Copied. Now you can remove notes to make it easier.',
    'Carpeta de una canción de Clone Hero o Rock Band (con notes.chart o notes.mid)': 'Clone Hero or Rock Band song folder (with notes.chart or notes.mid)',
    'En esa carpeta no hay notes.chart ni notes.mid.': 'There is no notes.chart or notes.mid in that folder.',
    'No se pudo leer notes.mid:\n\n%s': 'Could not read notes.mid:\n\n%s',
    'En esa carpeta no hay notes.chart.': 'There is no notes.chart in that folder.',
    'Leyendo el audio…': 'Reading the audio…',
    'No se pudo leer el audio:\n\n%s': 'Could not read the audio:\n\n%s',
    'Todavía no hay notas. ¿Guardar igual (solo audio y tempo)?': 'There are no notes yet. Save anyway (audio and tempo only)?',
    'Carpeta donde guardar la canción (se crea una carpeta «%s» adentro)': 'Folder to save the song in (a «%s» folder is created inside)',
    'Guardando la canción…': 'Saving the song…',
    'No se pudo guardar:\n\n%s': 'Could not save:\n\n%s',
    'Canción guardada en:\n%s\n\nSe abre en Clone Hero (copiá la carpeta a Songs) y en el Studio con «Abrir en el Studio».': 'Song saved in:\n%s\n\nIt opens in Clone Hero (copy the folder to Songs) and in the Studio with «Open in the Studio».',
    '%d notas en %s %s': '%d notes in %s %s',
    '%.3f BPM (fijo)': '%.3f BPM (fixed)',
    '%.1f BPM (variable, %d cambios)': '%.1f BPM (variable, %d changes)',
}

# «Crear chart» (tercera opcion del inicio)
TEXTOS.update({
    '<h1>%s</h1><p style="color:#8d93a5">¿Para qué juego querés crear la performance? ¿O querés crear el chart de una canción nueva?</p>': '<h1>%s</h1><p style="color:#8d93a5">Which game do you want to create the performance for? Or do you want to chart a new song?</p>',
    '🎼   Crear chart (canción nueva)': '🎼   Create chart (new song)',
    'Ya hay un chart abierto: %s': 'A chart is already open: %s',
    'Seguir con ese': 'Continue with it',
    'Empezar uno nuevo': 'Start a new one',
    'Carpeta con los audios de la canción (pistas separadas: guitarra, bajo, batería, voz…)': 'Folder with the song audio (separate stems: guitar, bass, drums, vocals…)',
    '◀  Volver al inicio': '◀  Back to start',
    '<p style="color:#8d93a5">Crear chart: elegís la carpeta con los audios de la canción (pistas separadas, con la voz), carteás guitarra, bajo, batería y voz,<br>y después la abrís en el editor para exportarla a Ultimate Edition (el lipsync sale de la pista de voz).</p>': '<p style="color:#8d93a5">Create chart: choose the folder with the song audio (separate stems, with the vocals), chart guitar, bass, drums and vocals,<br>then open it in the editor to export it to Ultimate Edition (the lipsync comes from the vocal stem).</p>',
    '<b>Crear chart</b>  <span style="color:#8d93a5">· cuando termines, «Abrir en el Studio» la abre en el editor para exportarla a Ultimate Edition</span>': '<b>Create chart</b>  <span style="color:#8d93a5">· when you finish, «Open in the Studio» opens it in the editor to export it to Ultimate Edition</span>',
    'Crear chart': 'Create chart',
    'Voz para lipsync (no suena)': 'Vocals for lipsync (not heard)',
    'Nota más grave del carril:': 'Lowest note on the lane:',
    '🎤  Detectar notas de la voz': '🎤  Detect vocal notes',
    'Saca las notas (tono y largo) de la pista de voz separada y las acomoda a la grilla. Después se corrigen a mano.': 'Takes the notes (pitch and length) from the separate vocal stem and snaps them to the grid. Then you fix them by hand.',
    'Letra…': 'Lyrics…',
    'Pegá la letra: cada sílaba va a una nota, en orden, desde la línea roja. Separá las sílabas con - (mi nu-me-ro).': 'Paste the lyrics: each syllable goes to one note, in order, from the red line. Separate syllables with - (mi nu-me-ro).',
    'Borrar notas de voz': 'Delete vocal notes',
    'Clic: poner / sacar / cambiar tono · arrastrar a la derecha: alargar · clic derecho: sílaba': 'Click: add / remove / change pitch · drag right: lengthen · right click: syllable',
    '%d notas de voz, %d con sílaba, %d frases': '%d vocal notes, %d with syllable, %d phrases',
    'Sílaba': 'Syllable',
    'Sílaba de esta nota (terminala en - si la palabra sigue en la próxima nota):': 'Syllable of this note (end it with - if the word continues on the next note):',
    'No hay pista de voz separada (un audio con el papel «Voz»).': 'There is no separate vocal stem (an audio with the «Vocals» role).',
    'Ya hay notas de voz. ¿Reemplazarlas por las detectadas?': 'There are already vocal notes. Replace them with the detected ones?',
    'Buscando las notas de la voz…': 'Finding the vocal notes…',
    'No se pudo leer la voz:': 'Could not read the vocals:',
    '%d notas de voz detectadas. Revisalas escuchando y poné la letra con «Letra…».': '%d vocal notes detected. Check them by listening and add the lyrics with «Lyrics…».',
    'Primero poné las notas de voz (a mano o con «Detectar notas de la voz»).': 'First add the vocal notes (by hand or with «Detect vocal notes»).',
    'Letra': 'Lyrics',
    'Pegá la letra. Cada sílaba va a una nota, en orden, desde la línea roja.': 'Paste the lyrics. Each syllable goes to one note, in order, from the red line.',
    'Separadas por espacio las palabras y por - las sílabas (mi nu-me-ro). Un + deja una nota sin sílaba (la misma sílaba sigue).': 'Words separated by spaces and syllables by - (mi nu-me-ro). A + leaves a note without a syllable (the same syllable continues).',
    '%d sílabas y %d notas desde la línea roja: sobran sílabas.': '%d syllables and %d notes from the red line: there are syllables left over.',
    '%d sílabas y %d notas desde la línea roja: quedan notas sin sílaba.': '%d syllables and %d notes from the red line: some notes have no syllable.',
    '¿Borrar todas las notas de voz?': 'Delete all vocal notes?',
    'En esa carpeta no hay audios (.wav, .ogg, .mp3, .flac, .opus).': 'That folder has no audio (.wav, .ogg, .mp3, .flac, .opus).',
    '¿Para qué juego querés crear el custom?': 'Which game do you want to create the custom for?',
    'Se abre la canción en el editor (cámaras, banda, luces y lipsync) y desde ahí se exporta.': 'The song opens in the editor (cameras, band, lights and lipsync) and is exported from there.',
})


# palabras y frases sueltas (de mas larga a mas corta): nombres de camaras, luces, filas, categorias y textos armados
# «Crear chart»: tempo fijo
TEXTOS.update({
    'BPM del tempo fijo: escribí el que quieras y apretá Enter (con «Tempo fijo» tildado).': 'Fixed tempo BPM: type the one you want and press Enter (with «Fixed tempo» checked).',
    'Tempo fijo': 'Fixed tempo',
    'Un solo BPM para toda la canción: el que mejor calza en todo el tema, con la grilla ubicada donde mejor cae. Destildado, la grilla sigue a la banda pulso a pulso (tempo variable).': 'One BPM for the whole song: the one that fits best across the whole track, with the grid placed where it lands best. Unchecked, the grid follows the band beat by beat (variable tempo).',
    'Un solo tempo para toda la canción con el BPM de la casilla, ubicado donde mejor calza con el audio.': 'One tempo for the whole song with the BPM in the box, placed where it best fits the audio.',
    'la canción se corre hasta %d ms de esta grilla': 'the song drifts up to %d ms from this grid',
    'calza en toda la canción': 'fits the whole song',
    'tempo variable: la grilla sigue a la banda': 'variable tempo: the grid follows the band',
    'Tempo fijo de %.3f BPM. La canción no fue grabada con click: en algún tramo se corre hasta %d ms de la grilla.': 'Fixed tempo of %.3f BPM. The song was not recorded to a click: in some part it drifts up to %d ms from the grid.',
    'Si las notas no caen con el audio, destildá «Tempo fijo» para que la grilla siga a la banda.': 'If the notes do not land with the audio, uncheck «Fixed tempo» so the grid follows the band.',
})

# «Crear chart»: highway del juego
TEXTOS.update({
    'Highway del juego abajo': 'Game highway below',
    'Abajo se ve el highway de Warriors of Rock como en el juego, a la par de la línea roja; arriba se cartea.': 'Below you see the Warriors of Rock highway as in the game, in step with the red line; you chart above.',
})

TEXTOS.update({
    'Velocidad': 'Speed',
    'Escuchar más lento o más rápido sin cambiar el tono: los dos highways siguen la música.': 'Listen slower or faster without changing the pitch: both highways follow the music.',
})

TEXTOS.update({
    'Agregando el silencio a los audios…': 'Adding the silence to the audio…',
    'Silencio al principio': 'Silence at the start',
    '¿Agregar silencio delante de los audios para que el highway llegue antes de la primera nota?\nSe recomiendan 3 segundos.\n0 = no agregar nada.': 'Add silence before the audio so the highway arrives before the first note?\n3 seconds are recommended.\n0 = add nothing.',
})

# Auto clips con IA y un solo Exportar
TEXTOS.update({
    'La IA está armando la performance…': 'The AI is building the performance…',
    '💾  Exportar': '💾  Export',
    'Esta canción ya tiene clips puestos. ¿Qué hago?': 'This song already has clips. What should I do?',
    'Completar: deja lo tuyo, corrige lo que en el juego se vería mal y llena lo vacío.\nCrear de nuevo: reemplaza cámaras, clips, momentos y animaciones.\n\nLas dos cosas se pueden deshacer.': 'Complete: keeps your work, fixes what would look wrong in the game and fills the gaps.\nCreate again: replaces cameras, clips, moments and animations.\n\nBoth can be undone.',
    'Completar y corregir': 'Complete and fix',
    'Crear de nuevo': 'Create again',
    'La IA arma cámaras, clips, momentos y animaciones según el género, el tempo, las secciones y lo que toca cada músico. Cada vez sale distinto.': 'The AI builds cameras, clips, moments and animations from the genre, tempo, sections and what each musician plays. Every run is different.',
    'Exporta para el juego que elegiste al abrir el Studio (%s).': 'Exports for the game you chose when opening the Studio (%s).',
    'Carpeta de destino (la carpeta de Mods donde va la canción)': 'Destination folder (the Mods folder for the song)',
    'No encontré nada para corregir ni completar': 'Found nothing to fix or complete',
})

# Escenas de video
TEXTOS.update({
    'Escenas de video': 'Video scenes',
    '🌌  Escenas de video': '🌌  Video scenes',
    ' Se ve en GHWoR: Ultimate Edition.': ' Shown in GHWoR: Ultimate Edition.',
    'Elegir la carpeta de la demo de Band Hero 2…': 'Choose the Band Hero 2 demo folder…',
    'Las escenas usan la esfera y el cubo de la demo de Band Hero 2. Doble clic para elegir su carpeta.': 'The scenes use the sphere and the cube of the Band Hero 2 demo. Double-click to choose its folder.',
    'ESCENA: la sala desaparece y los cuatro flotan adentro de la esfera de colores. Trae sus cámaras y animaciones.': 'SCENE: the venue disappears and the four float inside the colored sphere. It brings its own cameras and animations.',
    'ESCENA: cada músico en una cara del cubo de colores y la cámara lo recorre. Alrededor, el fondo que elijas con clic derecho.': 'SCENE: each musician on one face of the colored cube while the camera travels around it. Around it, the background you choose with a right click.',
    'ESCENA: se ve a un solo músico, sentado, y la cámara le da una vuelta entera. Atrás, el fondo que elijas con clic derecho.': 'SCENE: a single musician, seated, while the camera goes all the way around. Behind, the background you choose with a right click.',
    'ESCENA: la banda toca con este fondo alrededor en lugar de la sala, con tus cámaras y animaciones. Estirala por los bordes; con clic derecho elegís quiénes se ven.': 'SCENE: the band plays with this background around it instead of the venue, with your cameras and animations. Stretch it by its edges; right-click to choose who is seen.',
    '%s, la cámara le da la vuelta  ·  %.0f s': '%s, the camera goes around  ·  %.0f s',
    'Cubo': 'Cube',
    'Solo': 'Solo',
    'Fondo 360°': '360° background',
    'Una imagen mía…': 'An image of mine…',
    'Doble clic: elegís una imagen y la banda toca adentro. Lo mejor es una de 360 grados (2048 × 1024, los bordes izquierdo y derecho se unen); una foto común también sirve.': 'Double-click: choose an image and the band plays inside it. A 360-degree one is best (2048 × 1024, its left and right edges meet); an ordinary photo works too.',
    'Imagen para el fondo (mejor de 360 grados: el doble de ancho que de alto)': 'Image for the background (best a 360-degree one: twice as wide as tall)',
    'Imagen (*.png *.jpg *.jpeg *.webp *.bmp)': 'Image (*.png *.jpg *.jpeg *.webp *.bmp)',
    'No se pudo leer la imagen: %s': 'The image could not be read: %s',
    'Esa imagen no es de 360 grados (el doble de ancho que de alto): la completé con su espejo para que rodee a la banda sin que se note la unión.': 'That image is not a 360-degree one (twice as wide as tall): it was completed with its mirror so it surrounds the band without a visible seam.',
    'Cambiar el fondo': 'Change the background',
    'Músico': 'Musician',
    'Quiénes se ven': 'Who is seen',
    'Carpeta de la demo de Band Hero 2 / Guitar Hero 6 (la que tiene data)': 'Band Hero 2 / Guitar Hero 6 demo folder (the one with data)',
    'En esa carpeta no está la demo (falta data\\compressed\\ZONES\\Z_TestRH.pak.xen).': 'The demo is not in that folder (data\\compressed\\ZONES\\Z_TestRH.pak.xen is missing).',
    'Listo: ya podés usar las escenas de video.': 'Done: you can use the video scenes now.',
    'Escena de video: %s · inicio %.2f s · largo %.2f s · clic derecho para cambiarla': 'Video scene: %s · start %.2f s · length %.2f s · right-click to change it',
    'Escenas de video: %d. Se ven en GHWoR: Ultimate Edition, con la versión que las carga.': 'Video scenes: %d. Shown in GHWoR: Ultimate Edition, in the version that loads them.',
    'Escenas de video: %d. Este formato no las lleva: exportala a la carpeta de Mods para verlas.': 'Video scenes: %d. This format does not carry them: export to the Mods folder to see them.',
    'Solo: la cámara le da la vuelta': 'Solo: the camera goes around',
    'Hypersphere: la banda flota': 'Hypersphere: the band floats',
    'Hypersphere: la banda flota, cuatro tomas': 'Hypersphere: the band floats, four shots',
    'Cubo: un músico en cada cara': 'Cube: a musician on each face',
    'Atardecer sobre las nubes': 'Sunset above the clouds',
    'Bosque de noche': 'Forest at night',
    'Bosque turquesa': 'Turquoise forest', 'Bosque al atardecer': 'Forest at sunset', 'Universo': 'Universe',
    'Las escenas de video usan la esfera y el cubo de la demo de Band Hero 2, y no encuentro esa carpeta.': 'The video scenes use the sphere and the cube of the Band Hero 2 demo, and that folder was not found.',
    'Falta la imagen del fondo «%s».': 'The background image "%s" is missing.',
    'Los bloques del cubo de una canción comparten el fondo: elegí la misma imagen en todos.': "A song's cube blocks share their background: choose the same image in all of them.",
    'Falta la animación %08x de una escena de video.': 'Animation %08x of a video scene is missing.',
})

PALABRAS = {
    'Loops (se repiten)': 'Loops (repeat)',
    'Momentos por músico': 'Moments by musician',
    'Animaciones de canciones': 'Animations from songs',
    'Cámaras con animación': 'Animated cameras', 'Momentos de banda': 'Band moments', 'Luces y efectos': 'Lights and effects', 'Animaciones': 'Animations',
    'Cámaras': 'Cameras', 'Cámara': 'Camera', 'cámara': 'camera', 'cámaras': 'cameras', 'Animación': 'Animation', 'animación': 'animation', 'animaciones': 'animations',
    'Guitarrista': 'Guitarist', 'guitarrista': 'guitarist', 'Bajista': 'Bassist', 'bajista': 'bassist', 'Cantante': 'Singer', 'cantante': 'singer',
    'Baterista': 'Drummer', 'baterista': 'drummer', 'Vocalista': 'Vocalist', 'Escenario': 'Stage', 'escenario': 'stage', 'Público': 'Crowd', 'público': 'crowd',
    'no usada por WoR': 'not used by WoR', 'a través del escenario': 'across the stage', 'cerca': 'close', 'lejos': 'far', 'detrás': 'behind', 'extra': 'extra',
    'Vertical de atrás': 'Vertical from behind', 'Vertical de frente': 'Vertical from front', 'Órbita': 'Orbit', 'Momento': 'Moment', 'momento': 'moment', 'MOMENTO': 'MOMENT',
    'Color forzado del escenario': 'Forced stage color', 'Color forzado': 'Forced color', 'Focos en': 'Spotlights in', 'Foco del': 'Spotlight of the', 'encender': 'on', 'apagar': 'off',
    'amarillo': 'yellow', 'azul': 'blue', 'blanco': 'white', 'naranja': 'orange', 'rojo': 'red', 'verde': 'green', 'violeta': 'violet',
    'Estrobo': 'Strobe', 'Apagón': 'Blackout', 'Bajada': 'Fall', 'Subida': 'Rise', 'Clímax': 'Climax', 'Destello': 'Flash', 'Exposición': 'Exposure', 'Siluetas': 'Silhouettes',
    'Tensión': 'Tension', 'Preludio': 'Prelude', 'Resolución': 'Resolution', 'Ambientes': 'Ambiences', 'Pirotecnia especial': 'Special pyro', 'Pirotecnia (ambiente)': 'Pyro (ambient)', 'Pirotecnia': 'Pyro',
    'Reflector': 'Spotlight', 'Mezcla: corte seco': 'Mix: hard cut', 'corte seco': 'hard cut', 'Sin identificar': 'Unidentified', 'Música': 'Music', 'Canción': 'Song', 'canción': 'song',
    'Editor de canción': 'Song editor', 'LUZ:': 'LIGHT:', 'Luz': 'Light', 'Mano bajo': 'Bass hand', 'Mano guitarra': 'Guitar hand', 'primer plano': 'close-up', 'Especial': 'Special',
    'Vista:': 'View:', 'Escenario:': 'Venue:', 'Guitarrista:': 'Guitarist:', 'Bajista:': 'Bassist:', 'Cantante:': 'Singer:', 'Baterista:': 'Drummer:', 'Auto clips': 'Auto clips',
    'Se ve aplicada en la escena.': 'Shown applied in the scene.', 'inicio': 'start', 'largo': 'length', 'duración': 'duration',
}
# Panel de videoclips (panel_video.py)
TEXTOS.update({
    'Videoclips': 'Music videos',
    'Solo': 'Solo',
    'Sphere': 'Sphere',
    'Sphere larga': 'Long sphere',
    'Cubo': 'Cube',
    'Imágenes': 'Pictures',
    'Agregar una imagen mía…': 'Add a picture of mine…',
    'Efecto del cubo y la hypersphere': 'Cube and hypersphere effect',
    'El de siempre': 'The usual one',
    'Crear con mi color…': 'Create with my colour…',
    'Toma los dibujos y movimientos del efecto elegido arriba y los pinta del color que quieras': 'Takes the shapes and movements of the effect chosen above and paints them in any colour you like',
    'Cambiando: %s': 'Changing: %s',
    'Poné una escena en el cabezal, o hacé clic en una de la línea de tiempo para cambiarla.': 'Put a scene at the playhead, or click one on the timeline to change it.',
    'Color del efecto': 'Effect colour',
    '%s · lo pone en el cabezal': '%s · puts it at the playhead',
})
# Panel nuevo de letras, efectos y dibujo (panel_video.py, dibujo.py)
TEXTOS.update({'✨ Letras y efectos': '✨ Text & effects', '🎨 Dibujar': '🎨 Draw', '🎬 Videoclips': '🎬 Music videos', '1 · Qué poner': '1 · What to add', '2 · Dónde': '2 · Where', '3 · Lo que pusiste': '3 · What you added', '➕  Poner en el cabezal': '➕  Add at the playhead', 'Todavía no pusiste nada.': 'Nothing added yet.', 'Elegido': 'Selected', 'Elegí uno de arriba': 'Pick one above', 'Texto:': 'Text:', 'Lo que dicen las letras': 'What the letters say', 'Lugar': 'Position', 'Empieza': 'Starts', 'Largo': 'Length', 'Movimiento': 'Movement', 'Alto': 'Height', 'Dibujo': 'Drawing', 'Músico': 'Musician', 'Lado': 'Side', '🗑  Borrar': '🗑  Delete', '◀ 0,5 s': '◀ 0.5 s', '0,5 s ▶': '0.5 s ▶', 'Volver a su lugar de siempre': 'Back to its usual position', 'LETRAS': 'TEXT', 'EFECTOS DE ESCENA': 'SCENE EFFECTS', 'SOBRE UN MÚSICO': 'ON A MUSICIAN', 'TUYO': 'YOURS', 'Dibujo:': 'Drawing:', '(uno nuevo)': '(new one)', '🖼  Traer imagen…': '🖼  Bring a picture…', '⤢  Abrir grande…': '⤢  Open large…', 'Nombre': 'Name', '💾  Guardar': '💾  Save', '➕  Guardar y poner en el cabezal': '➕  Save and add at the playhead', 'Herramienta': 'Tool', 'Colores (los de las escenas del juego)': 'Colours (the game scene ones)', 'Grosor': 'Thickness', 'Formas rellenas': 'Filled shapes', 'Texto': 'Text', 'Fuente': 'Font', 'Pincel: trazo suave': 'Brush: soft stroke', 'Lápiz: trazo duro, sin suavizar': 'Pencil: hard stroke', 'Goma: borra (deja transparente)': 'Eraser: makes it transparent', 'Línea recta: apretá y arrastrá': 'Straight line: press and drag', 'Rectángulo: apretá y arrastrá (Shift: cuadrado)': 'Rectangle: press and drag (Shift: square)', 'Elipse: apretá y arrastrá (Shift: círculo)': 'Ellipse: press and drag (Shift: circle)', 'Balde: rellena la zona del mismo color': 'Bucket: fills the area of the same colour', 'Aerosol: puntitos': 'Spray: dots', 'Texto: escribilo abajo y hacé clic donde va': 'Text: type it below and click where it goes', 'Cuentagotas: toma el color del dibujo': 'Eyedropper: picks a colour from the drawing', 'Deshacer': 'Undo', 'Rehacer': 'Redo', 'Espejar el dibujo': 'Mirror the drawing', 'Borrar todo': 'Clear all', 'Letras y efectos 3D': '3D text & effects'})

# Mocaps (mocap.py)
TEXTOS.update({
    'Mis mocaps': 'My mocaps',
    'Importar un mocap (.bvh)…': 'Import a mocap (.bvh)…',
    'Convierte una captura de movimiento (de un video o de un traje) en animación de músico. Doble clic para elegir el archivo.': 'Turns a motion capture (from a video or a suit) into a musician animation. Double click to pick the file.',
    'Captura de movimiento': 'Motion capture',
})

# Animaciones del Estudio (animaciones_estudio.py)
TEXTOS.update({
    '%s  ·  %.0f s': '%s  ·  %.0f s',
    'Animaciones del Estudio': 'Studio Animations',
    'Meditación': 'Meditation',
    'Cumbia santafesina': 'Santa Fe cumbia',
    'Gestos para cantar': 'Singing gestures',
    'Los cuatro meditan en el aire': 'All four meditate in mid-air',
    'Baila suelto': 'Loose dancing',
    'Baila moviendo la cadera': 'Dancing with the hips',
    'Baila dando vueltas': 'Dancing with spins',
    'En pareja, de la mano': 'Couple, hand in hand',
    'En pareja, con vueltas': 'Couple, with spins',
    'Sacar a bailar al bajista': 'Ask the bassist to dance',
    'Te señala': 'Points at you',
    'El dedo que dice que no': 'Finger that says no',
    'La mano al corazón': 'Hand to the heart',
    'Al infierno': 'To hell',
    'Se acabó': 'It is over',
    'La vas a pagar': 'You will pay for it',
    'Puño en alto': 'Fist in the air',
    'CUMBIA SANTAFESINA, movimientos de un video real: se balancea y pisa cortito. Cantante deja lo suyo y baila 4 compases a 95 pulsos por minuto. No cambia la cámara. Viaja adentro de la canción.': 'SANTA FE CUMBIA, motion from a real video: swaying with short steps. The singer stops playing along and dances 4 bars at 95 beats per minute. It does not change the camera. It travels inside the song.',
    'CUMBIA SANTAFESINA, movimientos de un video real: se balancea y pisa cortito. Guitarrista deja lo suyo y baila 4 compases a 95 pulsos por minuto. No cambia la cámara. Viaja adentro de la canción.': 'SANTA FE CUMBIA, motion from a real video: swaying with short steps. The guitarist stops playing along and dances 4 bars at 95 beats per minute. It does not change the camera. It travels inside the song.',
    'CUMBIA SANTAFESINA, movimientos de un video real: se balancea y pisa cortito. Bajista deja lo suyo y baila 4 compases a 95 pulsos por minuto. No cambia la cámara. Viaja adentro de la canción.': 'SANTA FE CUMBIA, motion from a real video: swaying with short steps. The bassist stops playing along and dances 4 bars at 95 beats per minute. It does not change the camera. It travels inside the song.',
    'CUMBIA SANTAFESINA, movimientos de un video real: marca el paso con la cadera, casi en el lugar. Cantante deja lo suyo y baila 4 compases a 95 pulsos por minuto. No cambia la cámara. Viaja adentro de la canción.': 'SANTA FE CUMBIA, motion from a real video: marking the step with the hips, almost on the spot. The singer stops playing along and dances 4 bars at 95 beats per minute. It does not change the camera. It travels inside the song.',
    'CUMBIA SANTAFESINA, movimientos de un video real: marca el paso con la cadera, casi en el lugar. Guitarrista deja lo suyo y baila 4 compases a 95 pulsos por minuto. No cambia la cámara. Viaja adentro de la canción.': 'SANTA FE CUMBIA, motion from a real video: marking the step with the hips, almost on the spot. The guitarist stops playing along and dances 4 bars at 95 beats per minute. It does not change the camera. It travels inside the song.',
    'CUMBIA SANTAFESINA, movimientos de un video real: marca el paso con la cadera, casi en el lugar. Bajista deja lo suyo y baila 4 compases a 95 pulsos por minuto. No cambia la cámara. Viaja adentro de la canción.': 'SANTA FE CUMBIA, motion from a real video: marking the step with the hips, almost on the spot. The bassist stops playing along and dances 4 bars at 95 beats per minute. It does not change the camera. It travels inside the song.',
    'CUMBIA SANTAFESINA, movimientos de un video real: encadena varias vueltas. Cantante deja lo suyo y baila 4 compases a 95 pulsos por minuto. No cambia la cámara. Viaja adentro de la canción.': 'SANTA FE CUMBIA, motion from a real video: chaining several spins. The singer stops playing along and dances 4 bars at 95 beats per minute. It does not change the camera. It travels inside the song.',
    'CUMBIA SANTAFESINA, movimientos de un video real: encadena varias vueltas. Guitarrista deja lo suyo y baila 4 compases a 95 pulsos por minuto. No cambia la cámara. Viaja adentro de la canción.': 'SANTA FE CUMBIA, motion from a real video: chaining several spins. The guitarist stops playing along and dances 4 bars at 95 beats per minute. It does not change the camera. It travels inside the song.',
    'CUMBIA SANTAFESINA, movimientos de un video real: encadena varias vueltas. Bajista deja lo suyo y baila 4 compases a 95 pulsos por minuto. No cambia la cámara. Viaja adentro de la canción.': 'SANTA FE CUMBIA, motion from a real video: chaining several spins. The bassist stops playing along and dances 4 bars at 95 beats per minute. It does not change the camera. It travels inside the song.',
    'CUMBIA SANTAFESINA en pareja, movimientos de un video real. 4 compases a 95 pulsos por minuto. No cambia la cámara. Viaja adentro de la canción.': 'SANTA FE CUMBIA for a couple, motion from a real video. 4 bars at 95 beats per minute. It does not change the camera. It travels inside the song.',
    'CUMBIA SANTAFESINA, movimientos de un video real: quien canta va a buscar al bajista, lo toma de la mano y bailan dando vueltas. 8 compases a 95 pulsos por minuto. Trae sus cámaras. Viaja adentro de la canción.': 'SANTA FE CUMBIA, motion from a real video: the singer goes to get the bassist, takes them by the hand and they dance and spin. 8 bars at 95 beats per minute. It brings its own cameras. It travels inside the song.',
    'GESTO de quien canta, con el micrófono en su pie: arenga con el puño arriba en cada pulso. 2 compases a 95 pulsos por minuto. Trae sus cámaras. Viaja adentro de la canción.': 'GESTURE for the singer, with the microphone on its stand: cheers with a raised fist on every beat. 2 bars at 95 beats per minute. It brings its own cameras. It travels inside the song.',
    'GESTO de quien canta, con el micrófono en su pie: corta el aire con la mano. 2 compases a 95 pulsos por minuto. Trae sus cámaras. Viaja adentro de la canción.': 'GESTURE for the singer, with the microphone on its stand: cuts the air with one hand. 2 bars at 95 beats per minute. It brings its own cameras. It travels inside the song.',
    'GESTO de quien canta, con el micrófono en su pie: dice que no con el dedo y con la cabeza. 2 compases a 95 pulsos por minuto. Trae sus cámaras. Viaja adentro de la canción.': 'GESTURE for the singer, with the microphone on its stand: says no with finger and head. 2 bars at 95 beats per minute. It brings its own cameras. It travels inside the song.',
    'GESTO de quien canta, con el micrófono en su pie: amenaza con el puño. 2 compases a 95 pulsos por minuto. Trae sus cámaras. Viaja adentro de la canción.': 'GESTURE for the singer, with the microphone on its stand: threatens with a fist. 2 bars at 95 beats per minute. It brings its own cameras. It travels inside the song.',
    'GESTO de quien canta, con el micrófono en su pie: se lleva la mano al pecho y después la abre. 2 compases a 95 pulsos por minuto. Trae sus cámaras. Viaja adentro de la canción.': 'GESTURE for the singer, with the microphone on its stand: brings one hand to the chest, then opens it. 2 bars at 95 beats per minute. It brings its own cameras. It travels inside the song.',
    'GESTO de quien canta, con el micrófono en su pie: señala el piso y después levanta la palma, como las llamas. 2 compases a 95 pulsos por minuto. Trae sus cámaras. Viaja adentro de la canción.': 'GESTURE for the singer, with the microphone on its stand: points at the floor, then raises an open palm like a flame. 2 bars at 95 beats per minute. It brings its own cameras. It travels inside the song.',
    'GESTO de quien canta, con el micrófono en su pie: señala tres veces hacia el público. 2 compases a 95 pulsos por minuto. Trae sus cámaras. Viaja adentro de la canción.': 'GESTURE for the singer, with the microphone on its stand: points at the audience three times. 2 bars at 95 beats per minute. It brings its own cameras. It travels inside the song.',
    'Los cuatro flotan con las piernas cruzadas, uno al lado del otro. Quedan mejor con un fondo de 360 grados de las escenas de video. Trae sus cámaras. Viaja adentro de la canción.': 'All four float cross-legged, side by side. They look best with a 360-degree background from the video scenes. It brings its own cameras. It travels inside the song.',
})

_RX_PAL = None; _PLANT = []; _T = TEXTOS; _P = PALABRAS
ESPEC = r'%(?:\.\d+)?[sdfgr]|%08x|%05\.2f'


def _preparar(cod):
    """Tablas del idioma elegido: en tailandes, lo que no tenga traduccion queda en ingles."""
    global _RX_PAL, _PLANT, _T, _P
    _T, _P = dict(TEXTOS), dict(PALABRAS)
    if cod in ('th', 'id'):                                            # tailandes e indonesio: idioma_th.py / idioma_id.py
        import importlib
        m = importlib.import_module('idioma_' + cod); _T.update(m.TEXTOS); _P.update(m.PALABRAS)
    pal = sorted(_P, key=lambda k: -len(k))
    _RX_PAL = re.compile('|'.join('(?<![\\wÁÉÍÓÚáéíóúñÑ])' + re.escape(k) + '(?![\\wÁÉÍÓÚáéíóúñÑ])' for k in pal))
    _PLANT = []
    for es, tr in _T.items():
        if '%' not in es: continue
        rx = ''
        for parte in re.split('(' + ESPEC + '|%%)', es):
            if re.fullmatch(ESPEC, parte or ''): rx += '(.+?)'
            elif parte == '%%': rx += '%'
            else: rx += re.escape(parte)
        try: _PLANT.append((re.compile('^' + rx + '$', re.S), tr))
        except re.error: pass


_CACHE = {}


def traducir(t):
    if not isinstance(t, str) or not t: return t
    r = _CACHE.get(t)
    if r is not None: return r
    r = _traducir(t)
    if len(_CACHE) < 20000: _CACHE[t] = r
    return r


def _traducir(t):
    if t in _T: return _T[t]
    for rx, tr in _PLANT:
        m = rx.match(t)
        if m:
            vals = iter(m.groups())
            try: return re.sub(ESPEC, lambda _m: traducir(next(vals)), tr).replace('%%', '%')
            except StopIteration: break
    if chr(10) in t: return chr(10).join(traducir(x) for x in t.split(chr(10)))          # texto armado con varias lineas: cada una por su lado
    return _RX_PAL.sub(lambda m: _P[m.group(0)], t) if _RX_PAL else t


def instalar():
    """En ingles: engancha los textos de Qt. Hay que llamarlo despues de crear QApplication y antes de armar ventanas."""
    cod = actual()
    if cod == 'es': return False
    _preparar(cod)
    from PySide6 import QtWidgets, QtGui
    T = traducir
    def envolver(cls, nombre, pos=0):
        orig = getattr(cls, nombre, None)
        if orig is None: return
        def f(self, *a, _o=orig, **k):
            a = list(a)
            if len(a) > pos and isinstance(a[pos], str): a[pos] = T(a[pos])
            return _o(self, *a, **k)
        try: setattr(cls, nombre, f)
        except Exception: pass
    for cls, metodos in ((QtWidgets.QLabel, ('setText',)), (QtWidgets.QAbstractButton, ('setText',)), (QtWidgets.QWidget, ('setToolTip', 'setWindowTitle', 'setStatusTip')),
                         (QtWidgets.QLineEdit, ('setPlaceholderText',)), (QtWidgets.QGroupBox, ('setTitle',)), (QtGui.QAction, ('setText', 'setToolTip')),
                         (QtWidgets.QMenu, ('setTitle',)), (QtWidgets.QStatusBar, ('showMessage',)), (QtWidgets.QProgressDialog, ('setLabelText',)),
                         (QtWidgets.QMessageBox, ('setText', 'setInformativeText'))):
        for m in metodos: envolver(cls, m)
    envolver(QtWidgets.QComboBox, 'addItem'); envolver(QtWidgets.QTabWidget, 'addTab', 1); envolver(QtWidgets.QTreeWidgetItem, 'setText', 1); envolver(QtWidgets.QTreeWidgetItem, 'setToolTip', 1)
    for cls in (QtWidgets.QMenu, QtWidgets.QMenuBar, QtWidgets.QToolBar):
        for nombre in ('addAction', 'addMenu'):
            orig = getattr(cls, nombre, None)
            if orig is None: continue
            def f(self, *a, _o=orig, **k):
                a = list(a)
                for i, x in enumerate(a):
                    if isinstance(x, str): a[i] = T(x); break
                return _o(self, *a, **k)
            try: setattr(cls, nombre, f)
            except Exception: pass
    for nombre in ('information', 'warning', 'critical', 'question'):
        orig = getattr(QtWidgets.QMessageBox, nombre)
        def f(*a, _o=orig, **k):
            a = [T(x) if isinstance(x, str) else x for x in a]; return _o(*a, **k)
        setattr(QtWidgets.QMessageBox, nombre, staticmethod(f))
    for nombre in ('getOpenFileName', 'getSaveFileName', 'getExistingDirectory', 'getOpenFileNames'):
        orig = getattr(QtWidgets.QFileDialog, nombre)
        def f(*a, _o=orig, **k):
            a = [T(x) if isinstance(x, str) else x for x in a]; return _o(*a, **k)
        setattr(QtWidgets.QFileDialog, nombre, staticmethod(f))
    for nombre in ('getText', 'getDouble'):
        orig_gt = getattr(QtWidgets.QInputDialog, nombre)
        setattr(QtWidgets.QInputDialog, nombre, staticmethod(lambda *a, _o=orig_gt, **k: _o(*[T(x) if isinstance(x, str) else x for x in a], **k)))
    # constructores con texto: se reemplazan las clases del modulo por subclases que traducen
    for nombre in ('QLabel', 'QPushButton', 'QCheckBox', 'QRadioButton', 'QGroupBox', 'QToolButton', 'QMenu', 'QTreeWidgetItem'):
        base = getattr(QtWidgets, nombre)
        def init(self, *a, _b=base, **k):
            a = [T(x) if isinstance(x, str) else ([T(y) if isinstance(y, str) else y for y in x] if isinstance(x, list) and x and all(isinstance(y, str) for y in x) else x) for x in a]
            _b.__init__(self, *a, **k)
        setattr(QtWidgets, nombre, type(nombre, (base,), {'__init__': init}))
    orig_dt = QtGui.QPainter.drawText
    def dt(self, *a, _o=orig_dt, **k):
        return _o(self, *[T(x) if isinstance(x, str) else x for x in a], **k)
    QtGui.QPainter.drawText = dt                                    # textos dibujados a mano (filas de la linea, bloques, vista)
    base_a = QtGui.QAction
    def init_a(self, *a, _b=base_a, **k):
        a = [T(x) if isinstance(x, str) else x for x in a]; _b.__init__(self, *a, **k)
    QtGui.QAction = type('QAction', (base_a,), {'__init__': init_a})
    return True

# Canciones oficiales
TEXTOS.update({
    '🎤   Canción oficial de Warriors of Rock…': '🎤   Warriors of Rock official song…',
    'Se lee de tu copia del juego, con las cámaras, animaciones y momentos que trae.': 'Read from your own copy of the game, with the cameras, animations and moments it brings.',
    'Canción oficial de Warriors of Rock': 'Warriors of Rock official song',
    'Leyendo las canciones del juego…': "Reading the game's songs…",
    'Buscar por título o artista…': 'Search by title or artist…',
    '★ ya tiene tu versión en el juego': '★ your version is already in the game',
    'Ya editaste esta canción. ¿Con cuál seguimos?': 'You already edited this song. Which one do we continue with?',
    'Seguir con mi versión': 'Continue with my version',
    'Empezar de la original': 'Start from the original',
    'Audio para escuchar…': 'Audio to listen to…',
    'Volver a la original': 'Back to the original',
    'Audio para escuchar mientras editás (no se exporta)': 'Audio to listen to while editing (not exported)',
    'Sin sonido: elegí un audio tuyo con «Audio para escuchar…»': 'No sound: choose an audio file of yours with «Audio to listen to…»',
    'Preparando el audio…': 'Preparing the audio…',
    'No se pudo leer ese audio.': 'That audio could not be read.',
    'Exportando la performance…': 'Exporting the performance…',
    'En el juego ya está la original.': 'The original is already in the game.',
    '¿Sacar del juego tu versión de esta canción y volver a la original?': 'Remove your version of this song from the game and go back to the original?',
    'Listo: en el juego está la original.': 'Done: the original is in the game.',
    'De la canción': 'From the song',
    'Abrir': 'Open',
})

# Crear chart: seleccionar, copiar y pegar
TEXTOS.update({
    'Seleccionar notas': 'Select notes',
    'Copiar notas': 'Copy notes',
    'Cortar notas': 'Cut notes',
    'Pegar en la línea roja': 'Paste at the red line',
    'Borrar selección': 'Delete selection',
    'Ctrl+V · reemplaza lo que haya en ese tramo': 'Ctrl+V · replaces whatever is in that range',
    'Supr': 'Del',
    '%d notas seleccionadas': '%d notes selected',
    'Lo copiado es de otro tipo de instrumento': 'What you copied is from another kind of instrument',
    'Prendido, arrastrar en el highway de arriba elige notas en vez de ponerlas (tecla S). Sin prenderlo: Ctrl+arrastrar o arrastrar con el botón derecho.': 'When on, dragging on the upper highway selects notes instead of adding them (S key). Without it: Ctrl+drag or drag with the right button.',
    '<b>Copiar y pegar</b><br>Ctrl+arrastrar (o botón derecho): elegir notas<br>Ctrl+clic: sumar / sacar una<br>Ctrl+C / Ctrl+X / Ctrl+V: copiar, cortar, pegar en la línea roja<br>Supr: borrar · Esc: soltar · Ctrl+A: todas': '<b>Copy and paste</b><br>Ctrl+drag (or right button): select notes<br>Ctrl+click: add / remove one<br>Ctrl+C / Ctrl+X / Ctrl+V: copy, cut, paste at the red line<br>Del: delete · Esc: deselect · Ctrl+A: all',
})

TEXTOS.update({
    'Cámaras de la escena': 'Scene cameras',
    '🎥  Editar las cámaras de Song 2…': '🎥  Edit the Song 2 cameras…',
    'Las tomas propias de la escena de Band Hero 2 (Song 2): moverlas, cambiar adónde miran, el zoom, agregar o sacar tomas. Se ven en la vista 3D mientras editás.': 'The own shots of the Band Hero 2 scene (Song 2): move them, change where they look, the zoom, add or remove shots. They show in the 3D view while you edit.',
    'Cámaras de la escena · Song 2': 'Scene cameras · Song 2',
    'Las tomas propias de la escena de Song 2: elegí una a la izquierda y cambiá sus puntos. La vista 3D (modo Juego) muestra la toma que cae en el cabezal. Tip: acomodá la vista 3D libre como te guste y apretá «Copiar la vista 3D».': 'The own shots of the Song 2 scene: pick one on the left and change its points. The 3D view (Game mode) shows the shot under the playhead. Tip: frame the free 3D view as you like and press «Copy the 3D view».',
    '➕  Toma en el cabezal': '➕  Shot at the playhead',
    'Agrega una toma de 2 segundos donde está el cabezal': 'Adds a 2-second shot at the playhead',
    '🗑  Borrar la toma': '🗑  Delete the shot',
    'Saca la toma elegida: ahí vuelven las cámaras originales de la canción': "Removes the chosen shot: the song's original cameras come back there",
    '▶  Ir a la toma': '▶  Go to the shot',
    'Lleva el cabezal al principio de la toma': 'Moves the playhead to the start of the shot',
    'Empieza (s)': 'Starts (s)',
    'Termina (s)': 'Ends (s)',
    'Momento %': 'Moment %',
    'Altura': 'Height',
    'Distancia': 'Distance',
    'Mira X': 'Look X',
    'Mira altura': 'Look height',
    'Mira distancia': 'Look distance',
    'Zoom (°)': 'Zoom (°)',
    'Giro (°)': 'Roll (°)',
    'Dónde cae el punto dentro de la toma: 0 = al empezar, 100 = al terminar': 'Where the point falls inside the shot: 0 = at the start, 100 = at the end',
    'Cámara: metros a la derecha (+) o a la izquierda (−) del cantante, vistos desde el público': 'Camera: metres to the right (+) or left (−) of the singer, seen from the crowd',
    'Cámara: metros de altura sobre el piso': 'Camera: metres above the floor',
    'Cámara: metros hacia el público (+) o hacia atrás del escenario (−)': 'Camera: metres toward the crowd (+) or toward the back of the stage (−)',
    'Adónde mira: derecha/izquierda': 'Where it looks: right/left',
    'Adónde mira: altura': 'Where it looks: height',
    'Adónde mira: hacia el público o hacia atrás': 'Where it looks: toward the crowd or the back',
    'Campo visual en grados: más chico = más cerca (zoom)': 'Field of view in degrees: smaller = closer (zoom)',
    'Inclinación de la cámara en grados': 'Camera tilt in degrees',
    '➕  Punto': '➕  Point',
    'Agrega un punto a mitad de camino': 'Adds a point halfway',
    '🗑  Punto': '🗑  Point',
    'Saca el punto elegido (quedan al menos dos)': 'Removes the chosen point (at least two remain)',
    '📷  Copiar la vista 3D': '📷  Copy the 3D view',
    'Pone en el punto elegido la cámara y el lugar adonde mira la vista 3D libre': "Puts the free 3D view's camera and target into the chosen point",
    '👁  Ver el punto': '👁  See the point',
    'Lleva el cabezal al momento del punto elegido': "Moves the playhead to the chosen point's moment",
    '⟲  Volver a las de fábrica': '⟲  Back to the defaults',
    'Descarta lo editado y vuelve a las tomas que trae la escena': "Discards your edits and goes back to the scene's own shots",
    '💾  Guardar': '💾  Save',
    'Guarda las tomas: se usan la próxima vez que se arme Song 2': 'Saves the shots: used the next time Song 2 is built',
    'Elegí un punto de la tabla y acomodá la vista 3D en modo libre.': 'Pick a point in the table and frame the 3D view in free mode.',
    '¿Descartar lo editado y volver a las tomas de fábrica?': 'Discard your edits and go back to the default shots?',
    '¿Guardar los cambios de las cámaras?': 'Save the camera changes?',
    'Sin guardar': 'Unsaved',
    'Guardado · se usa al armar Song 2': 'Saved · used when Song 2 is built',
    'Cámara de la escena (Song 2) · editándola': 'Scene camera (Song 2) · editing',
})

TEXTOS.update({
    'Dibujo propio': 'Own drawing',
    'Un dibujo tuyo (hecho en el Studio o traído de una imagen) con volumen arriba de la banda: aparece, flota o vuela a la cámara.': 'A drawing of yours (made in the Studio or brought from an image) with volume above the band: it appears, floats or flies to the camera.',
    'Dibujo': 'Drawing',
    'Movimiento': 'Movement',
    'Alto': 'Height',
    '(elegí o dibujá uno)': '(pick or draw one)',
    'Dibujar uno nuevo o traer una imagen': 'Draw a new one or bring an image',
    'Retocar el dibujo elegido': 'Touch up the chosen drawing',
    'Aparece y se acerca': 'Appears and comes closer',
    'Flota': 'Floats',
    'Vuela a la cámara': 'Flies to the camera',
    'Salta del piso': 'Jumps from the floor',
    'Dibujo para un efecto': 'Drawing for an effect',
    'Colores (los de las escenas del juego)': "Colours (the game scenes' ones)",
    'Pincel': 'Brush',
    'Goma': 'Eraser',
    '↶  Deshacer': '↶  Undo',
    '🗑  Borrar todo': '🗑  Clear all',
    '🖼  Traer una imagen…': '🖼  Bring an image…',
    'Vuelve un trazo atrás': 'Goes back one stroke',
    'Deja el dibujo vacío': 'Leaves the drawing empty',
    'Pone una imagen tuya (PNG con transparencia es lo mejor); sus colores se llevan a los de la paleta': 'Puts an image of yours (PNG with transparency is best); its colours are taken to the palette ones',
    'Así queda en el juego (colores de la paleta):': 'How it looks in the game (palette colours):',
    'Nombre': 'Name',
    'Imagen para el efecto': 'Image for the effect',
    'No pude abrir esa imagen.': 'I could not open that image.',
    'El dibujo está vacío.': 'The drawing is empty.',
    'Leyendo las animaciones, momentos y luces de tus juegos (solo la primera vez, unos 2 minutos)…': 'Reading the animations, moments and lights of your games (first time only, about 2 minutes)…',
    'Efectos 3D de escena': '3D scene effects',
    '➕  Poner': '➕  Place',
    'Pone el efecto elegido donde está el cabezal': 'Places the chosen effect at the playhead',
    'Con su cámara': 'With its camera',
    '🗑  Sacar': '🗑  Remove',
    'Saca el efecto elegido': 'Removes the chosen effect',
    '🎥  Cámaras de la escena…': '🎥  Scene cameras…',
    'Texto': 'Text',
    'Color': 'Colour',
    'Músico': 'Musician',
    'Lado': 'Side',
    'Empieza': 'Starts',
    'Largo': 'Length',
    'Izquierda': 'Left',
    'Derecha': 'Right',
    'Texto del efecto': 'Effect text',
    'Listo': 'Done',
})

TEXTOS.update({
    'Estelas de luz': 'Light streaks',
    'Las manos del músico dejan estelas de luz de color que se van apagando (como en Band Hero 2).': "The musician's hands leave coloured light streaks that fade out (like in Band Hero 2).",
    'Cintas que giran': 'Spinning ribbons',
    'Cintas de luz que giran alrededor del cuerpo del músico (como BH2_LightStreaks).': 'Light ribbons spinning around the musician (like BH2_LightStreaks).',
    'Chispazo en la mano': 'Hand spark burst',
    'Una explosión chica de rayitas de luz en la mano del músico (por ejemplo, al tocar el micrófono).': 'A small burst of light streaks in the musician\'s hand (for example, when touching the mic).',
    'Lluvia de monedas': 'Coin rain',
    'Monedas doradas que caen girando sobre la banda.': 'Golden coins falling over the band.',
})

TEXTOS.update({'❓  Tutorial: cómo se usa el editor': '❓  Tutorial: how to use the editor', 'Tutorial del editor': 'Editor tutorial', '◀ Anterior': '◀ Previous', 'Siguiente ▶': 'Next ▶', 'Terminar ✔': 'Finish ✔'})

TEXTOS.update({'Detalle guardado en:': 'Details saved to:'})

TEXTOS.update({
    'Las manos del músico dejan estelas de luz de color: varias cintas finitas que siguen la mano y se apagan (como en Band Hero 2).': "The musician's hands leave coloured light streaks: several thin ribbons that follow the hand and fade out (like in Band Hero 2).",
    'Cinta de la guitarra': 'Guitar ribbon',
    'Una cinta de luz gruesa y suave que sale del mástil de la guitarra y la sigue (como en Band Hero 2).': "A thick, soft light ribbon that comes off the guitar's neck and follows it (like in Band Hero 2).",
    'Luces en las manos': 'Hand lights',
    'Un brillo de luz pegado a cada mano del músico.': "A glow of light on each of the musician's hands.",
    'Chispitas eléctricas en la mano del músico que terminan en una explosión de rayitas de luz (por ejemplo, al tocar el micrófono).': "Electric sparks in the musician's hand that end in a burst of light streaks (for example, when touching the mic).",
})
