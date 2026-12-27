"""FSB4 audio cifrado GHWT/GH5 por nombre. Conserva los datos XMA originales."""
import pathlib
from qblib import key as qbkey
REVERSE=bytes(int(f'{i:08b}'[::-1],2) for i in range(256))
def fsb_key(filename):
 name=pathlib.Path(filename).name.lower()
 if name.endswith('.xen'):name=name[:-4]
 if name.endswith('.fsb'):name=name[:-4]
 if name.startswith('adlc'):name=name[1:]
 if not name:raise ValueError('Nombre de audio vacío')
 acc=0xffffffff;mixed=[]
 for i in range(32):
  acc=qbkey(name[i%len(name)])^acc;mixed.append(name[acc%len(name)])
 result=[]
 for i in range(31):
  acc=(qbkey(mixed[i])^acc)>>(i&3);v=acc&255
  if not v:break
  result.append(v)
 if not result:raise ValueError('Clave de audio vacía para '+name)
 return bytes(result)
def xor_bytes(data,key,offset=0):
 n=len(data)
 if not n:return data
 key=(key[offset%len(key):]+key[:offset%len(key)])
 mask=(key*((n+len(key)-1)//len(key)))[:n]
 return (int.from_bytes(data,'little')^int.from_bytes(mask,'little')).to_bytes(n,'little')
def identify(path):
 p=pathlib.Path(path)
 with p.open('rb') as f:header=f.read(32)
 if header[:4]==b'FSB4':return 'plain'
 raw=xor_bytes(header.translate(REVERSE),fsb_key(p.name))
 if raw[:4]==b'FSB4':return 'ghwt'
 raise ValueError('Formato de audio no reconocido: '+str(p))
def transform(source,target,target_name):
 source=pathlib.Path(source);target=pathlib.Path(target);kind=identify(source);kout=fsb_key(target_name);kin=fsb_key(source.name) if kind=='ghwt' else None
 target.parent.mkdir(parents=True,exist_ok=True);offset=0
 with source.open('rb') as r,target.open('wb') as w:
  while True:
   data=r.read(1048576)
   if not data:break
   plain=xor_bytes(data.translate(REVERSE),kin,offset) if kin else data
   w.write(xor_bytes(plain,kout,offset).translate(REVERSE));offset+=len(data)
 return kind
