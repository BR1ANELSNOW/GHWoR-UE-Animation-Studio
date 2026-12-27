# Qué necesita el Studio de tus juegos

GHWoR UE Animation Studio **no trae nada de los juegos**: ni animaciones, ni cámaras, ni momentos de banda, ni luces, ni personajes, ni escenarios.
Todo eso lo lee de **tu propia copia**. Cada persona usa lo que tiene; no se comparte nada.

## 1. Qué carpeta elegir

La primera vez que abrís el Studio te pide tu **GHWoR: Ultimate Edition**. Con los demás Guitar Hero importados desde su launcher, sus animaciones, cámaras y momentos aparecen solos. Sirve cualquiera de estas:

- La carpeta de **GHWoR: Ultimate Edition** (la que tiene `GHWoRRecomp.exe`; el juego está adentro, en `assets\data`).
- La carpeta de **Guitar Hero: Warriors of Rock** (la que tiene `data\compressed`).
- Una carpeta que tenga **varios Guitar Hero adentro**, cada uno en su subcarpeta. Ahí también aparecen las animaciones, cámaras y momentos de esos juegos.

Los juegos se reconocen **por las canciones que traen**, no por el nombre de la carpeta. Podés llamarlas como quieras.

| Juego | Es obligatorio | Qué aporta |
|---|---|---|
| Guitar Hero: Warriors of Rock | **Sí** | Personajes, escenarios, cámaras, loops de banda, luces, plantillas de animación y de cara |
| Guitar Hero 5 | No | Más animaciones, cámaras y momentos de banda |
| Band Hero | No | Lo mismo |
| Guitar Hero World Tour | No | Animaciones, momentos de banda y el esqueleto exacto de los músicos |
| Guitar Hero: Metallica, Van Halen, Smash Hits | No | Más animaciones, cámaras y momentos |

Cada juego tiene que estar **descomprimido como lo deja la consola**: `data\compressed\SONGS`, `PAK`, `ZONES`… (mayúsculas o minúsculas, da igual).

## 2. Qué arma la primera vez

Al abrir el Studio con una carpeta nueva aparece **"Leyendo las animaciones, momentos y luces de tus juegos…"**. Tarda uno o dos minutos, una sola vez. Si después importás algo más con el launcher, se actualiza al abrir una canción.
El resultado queda en tu PC, en:

```
%APPDATA%\GHWoR UE Animation Studio\datos_juego\<una carpeta por cada carpeta de juegos elegida>\
```

| Archivo | Qué es |
|---|---|
| `biblioteca.pkl` | Dónde está cada animación (.ska) en tus juegos: juego, archivo y posición |
| `momentos.pkl` | Los momentos de banda (clips de varios músicos a la vez) de las canciones |
| `luces.pkl` | Las notas de luces de las canciones de WoR, por tipo de sección (estrofa, estribillo…) |
| `loops.pkl` | Los loops de banda que usan las canciones de WoR |
| `camaras.pkl` | Las animaciones de cámara de la biblioteca |
| `poses.pkl` | Bocas y gestos (ojos, cejas, mejillas) de los cantantes de WoR, para el lipsync de los custom |
| `wt_clases_idx.pkl` | Las clases de clips de World Tour (solo si lo tenés) |

Además lee al vuelo, cuando los necesita:

- **Plantilla de animación**: de la canción `SuddenDeathGH6Career` de WoR.
- **Plantilla de cara**: de la canción `FreeRide` de WoR.
- **Esqueleto de los músicos**: de `ZONES\global.pab` de World Tour, Metallica, Smash Hits o Van Halen. Si no tenés ninguno de esos, usa el de WoR (`PAK\global_skeletons`), que tiene los mismos huesos.
- **Cámaras de cada escenario, personajes, instrumentos, salas y loops**: siempre directo del juego.

**Para volver a armar todo**, por ejemplo si agregaste un juego, borrá esa carpeta de `datos_juego`. Si elegís otra carpeta de juegos, se arma sola.

## 3. Qué trae el Studio adentro (y por qué no es del juego)

Solo cosas propias: listas de **claves y nombres**, reglas y números medidos por nosotros, y nuestras animaciones (`data\estudio`). Por ejemplo:

- El catálogo de cámaras que sirven, con nombres en español.
- `momentos_receta.pkl`: el **orden y los nombres** de los momentos, para que un proyecto guardado siga apuntando al mismo momento en cualquier PC. No trae los clips; esos se leen de tu juego.
- La red de los auto clips.
- Los fondos de las escenas de video.

Si una entrada pide algo de un juego que no tenés, el Studio no la ofrece y sigue con el resto.

## 4. Efectos 3D de escena y dibujos propios

- **Dónde están:** en el panel **Videoclips**, sección **Efectos 3D de escena**. Hay 24 efectos.
- **Dibujo propio:** con **✏** dibujás tu efecto en el Studio o traés una imagen (PNG con transparencia es lo mejor). Cada color se lleva al más parecido de los 16 de la paleta de las escenas y se vuelve una pieza con volumen. Le elegís el **alto** y cómo se **mueve**: aparece, flota, vuela a la cámara o salta del piso.
- **Dónde se guardan los dibujos:** con el proyecto (`dibujos`), y viajan con la canción al exportar.
- **Cómo se ven en el juego:** exportando a la **carpeta Mods**; el formato de descarga de contenido no los lleva. Además tiene que haber al menos una canción importada con el launcher de Ultimate Edition, porque el Studio habilita los guiones de los efectos en su `songs.txt`.
- **Tope de peso:** la escena puede pesar hasta 4,25 MB. Si te pasás, el Studio avisa cuáles efectos sacar.

## 5. Lipsync y expresiones de los custom

Clone Hero, Rock Band, Stage Tour y charts nuevos: la boca sigue el lipsync de la canción (o la voz, si no trae), con las bocas nativas de WoR.
Los ojos, las cejas y las mejillas se copian del pedazo de cara nativa donde el cantante abre la boca de forma más parecida.

Los archivos sacados de Rock Band 3 (`visemas_rb3.pkl` y otros) **ya no viajan** en el Studio. Quien los tenga puede ponerlos en `%APPDATA%\GHWoR UE Animation Studio\Rock Band 3` y se usan solos.
