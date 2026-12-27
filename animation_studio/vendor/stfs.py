"""Lector minimo de paquetes STFS de Xbox 360 (LIVE / PIRS / CON): lista y extrae archivos.

Uso:
  stfs.py <paquete> ls                 lista los archivos (ruta, tamano)
  stfs.py <paquete> x <carpeta> [filtro]  extrae (todo, o solo las rutas que contengan <filtro>)

Estructura (Free60): cabecera hasta 0xB000; bloques de 0x1000; cada 0xAA bloques de datos hay una tabla de hashes de nivel 0
(cada 0xAA*0xAA, una de nivel 1; cada 0xAA^3, una de nivel 2). La tabla de archivos usa entradas de 0x40 bytes.
'blockSeparation' bit 0 = 1: las tablas ocupan 1 bloque; = 0: ocupan 2 (formato escribible).
"""
import os, struct, sys

BLOQUE = 0x1000
AA = 0xAA
NIVEL1 = AA * AA
NIVEL2 = AA * AA * AA


class Stfs:
    def __init__(self, ruta):
        self.f = open(ruta, 'rb')
        self.f.seek(0)
        self.magia = self.f.read(4)
        if self.magia not in (b'LIVE', b'PIRS', b'CON '): raise ValueError('no es un paquete STFS: %r' % self.magia)
        self.f.seek(0x344)
        self.tipo, _ver, self.tam_contenido, self.media_id = struct.unpack('>IIQI', self.f.read(20))
        self.f.seek(0x360); self.titulo_id = struct.unpack('>I', self.f.read(4))[0]
        self.f.seek(0x379); v = self.f.read(0x24)
        self.sep = v[2]
        self.tabla_bloques = struct.unpack('<H', v[3:5])[0]
        self.tabla_inicio = int.from_bytes(v[5:8], 'little')
        self.asignados = struct.unpack('>I', v[0x1c:0x20])[0]
        self.f.seek(0x411); self.nombre = self.f.read(0x80).decode('utf-16-be', 'replace').split('\0')[0]
        self.paso = 1 if (self.sep & 1) else 2           # bloques que ocupa cada tabla de hashes
        self.base = 0xB000                                   # direccion de la primera tabla de hashes de nivel 0

    # ---- direcciones ----
    def dir_bloque(self, n):
        """Direccion en el archivo del bloque de datos n."""
        a = (n // AA + 1) * self.paso
        if n >= AA: a += (n // NIVEL1 + 1) * self.paso
        if n >= NIVEL1: a += (n // NIVEL2 + 1) * self.paso
        return self.base + (n + a) * BLOQUE if False else 0xC000 - self.paso * BLOQUE + (n + a) * BLOQUE

    def dir_tabla0(self, n):
        """Direccion de la tabla de hashes de nivel 0 que cubre el bloque n."""
        g = n // AA
        a = g * AA                                             # primer bloque del grupo
        # la tabla esta justo antes del primer bloque de datos del grupo (salvo el caso borde de los niveles superiores)
        d = self.dir_bloque(a) - self.paso * BLOQUE if g else 0xC000 - self.paso * BLOQUE
        if self.paso == 2: d = self.dir_bloque(a) - 2 * BLOQUE if g else 0xB000
        return d

    def siguiente(self, n):
        """Bloque siguiente de la cadena (de la tabla de hashes de nivel 0)."""
        self.f.seek(self.dir_tabla0(n) + (n % AA) * 0x18 + 0x15)
        return int.from_bytes(self.f.read(3), 'big')

    def leer_bloque(self, n):
        self.f.seek(self.dir_bloque(n)); return self.f.read(BLOQUE)

    def cadena(self, inicio, cantidad, consecutivo):
        if consecutivo: return list(range(inicio, inicio + cantidad))
        out, n = [], inicio
        for _ in range(cantidad):
            out.append(n); n = self.siguiente(n)
        return out

    # ---- archivos ----
    def entradas(self):
        datos = b''.join(self.leer_bloque(b) for b in self.cadena(self.tabla_inicio, self.tabla_bloques, True))
        res = []
        for i in range(self.tabla_bloques * (BLOQUE // 0x40)):
            e = datos[i * 0x40:(i + 1) * 0x40]
            nlen = e[0x28] & 0x3f
            if nlen == 0: break
            nombre = e[:nlen].decode('ascii', 'replace')
            flags = e[0x28]
            res.append(dict(i=i, nombre=nombre, dir=bool(flags & 0x80), consecutivo=bool(flags & 0x40),
                            bloques=int.from_bytes(e[0x29:0x2c], 'little'), inicio=int.from_bytes(e[0x2f:0x32], 'little'),
                            padre=struct.unpack('>h', e[0x32:0x34])[0], tam=struct.unpack('>I', e[0x34:0x38])[0]))
        for e in res:
            partes, p = [e['nombre']], e['padre']
            while p != -1 and 0 <= p < len(res): partes.append(res[p]['nombre']); p = res[p]['padre']
            e['ruta'] = '/'.join(reversed(partes))
        return res

    def leer(self, e):
        if e['dir'] or e['tam'] == 0: return b''
        out = bytearray()
        for b in self.cadena(e['inicio'], e['bloques'], e['consecutivo']): out += self.leer_bloque(b)
        return bytes(out[:e['tam']])

    def extraer(self, e, destino):
        ruta = os.path.join(destino, *e['ruta'].split('/'))
        if e['dir']: os.makedirs(ruta, exist_ok=True); return
        os.makedirs(os.path.dirname(ruta), exist_ok=True)
        with open(ruta, 'wb') as g:
            restante = e['tam']
            for b in self.cadena(e['inicio'], e['bloques'], e['consecutivo']):
                g.write(self.leer_bloque(b)[:restante]); restante -= BLOQUE
                if restante <= 0: break


if __name__ == '__main__':
    s = Stfs(sys.argv[1])
    if sys.argv[2] == 'ls':
        print('%s | titulo %08x | tipo %x | %s | sep %d | archivos...' % (s.magia.decode(), s.titulo_id, s.tipo, s.nombre, s.sep))
        for e in s.entradas(): print('%s%10d  %s' % ('D' if e['dir'] else ' ', e['tam'], e['ruta']))
    elif sys.argv[2] == 'x':
        filtro = sys.argv[4].lower() if len(sys.argv) > 4 else ''
        n = 0
        for e in s.entradas():
            if filtro and filtro not in e['ruta'].lower() and not e['dir']: continue
            s.extraer(e, sys.argv[3]); n += 1
        print('extraidos', n)
