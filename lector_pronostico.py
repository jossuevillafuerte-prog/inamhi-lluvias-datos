"""Lee el pronóstico de lluvias de 12 horas del INAMHI (PDF de tres láminas: Costa y Galápagos, Sierra, Amazonía).
Tres lecturas se controlan entre sí: el color del cuadro, la etiqueta escrita y el mapa. Si algo no cuadra, lanza NoSegura."""
import datetime as dt, difflib, io, os, re, subprocess, tempfile, unicodedata
from pathlib import Path

AQUI = Path(__file__).resolve().parent
NIVEL = {'leve': 1, 'moderada': 2, 'fuerte': 3, 'tormenta': 4}
COLOR = {1: (244, 212, 0), 2: (247, 160, 0), 3: (230, 0, 18), 4: (88, 88, 88)}
MES = {m: i for i, m in enumerate('ENE FEB MAR ABR MAY JUN JUL AGO SEP OCT NOV DIC'.split(), 1)}
ZONAS = {'LAS GOLONDRINAS': 'ZONA|1', 'MANGA DEL CURA': 'ZONA|2', 'EL PIEDRERO': 'ZONA|3'}
PARTES = {'PUNA': 'GUAYAS|GUAYAQUIL', 'TENGUEL DE GUAYAQUIL': 'GUAYAS|GUAYAQUIL', 'TENGUEL': 'GUAYAS|GUAYAQUIL',
          'QUITO NORTE': 'PICHINCHA|QUITO', 'QUITO SUR': 'PICHINCHA|QUITO', 'QUITO CENTRO': 'PICHINCHA|QUITO',
          'OCCIDENTE DE QUITO': 'PICHINCHA|QUITO', 'NOROCCIDENTE DE QUITO': 'PICHINCHA|QUITO', 'VALLES DE QUITO': 'PICHINCHA|QUITO'}
OTROS = {'24 DE MAYO': 'DE MAYO', 'GRAL ANTONIO ELIZALDE': 'GENERAL ANTONIO ELIZALDE', 'YANTZAZA': 'YANTZAZA', 'YAGUACHI': 'SAN JACINTO DE YAGUACHI',
         'EL COCA': 'FRANCISCO DE ORELLANA', 'ORELLANA': 'FRANCISCO DE ORELLANA', 'LOS BANCOS': 'SAN MIGUEL DE LOS BANCOS', 'PELILEO': 'SAN PEDRO DE PELILEO',
         'PILLARO': 'SANTIAGO DE PILLARO', 'URCUQUI': 'SAN MIGUEL DE URCUQUI', 'BANOS': 'BANOS DE AGUA SANTA', 'AROSEMENA TOLA': 'CARLOS JULIO AROSEMENA TOLA'}

class NoSegura(Exception):
    """La lectura no cumple los controles: hay que revisarla a mano."""

nz = lambda s: re.sub(r'\s+', ' ', re.sub(r'[^A-Z0-9 ]', ' ', unicodedata.normalize('NFD', s.upper()).encode('ascii', 'ignore').decode())).strip()

from ocr import palabras

def vigencia(t):
    u = nz(t)
    h = re.search(r'\b([\dO]{2})H[0O]{2} (?:A )?([\dO]{2})H[0O]{2}', u)      # el reconocimiento confunde 00 con OO
    f = re.search(r'\b(\d{1,2})(?: (?:DE )?[A-Z]{3,10}(?: (?:DE )?20\d\d)?)??(?: Y (?:[A-Z]+ )?(\d{1,2}))? (?:DE )?(ENE|FEB|MAR|ABR|MAY|JUN|JUL|AGO|SEP|OCT|NOV|DIC)[A-Z]* (?:DE )?(20\d\d)', u)
    if not h or not f:
        raise NoSegura('no se reconoce la fecha o el horario del pronóstico')
    a, b = (int(h[i].replace('O', '0')) for i in (1, 2))
    fin = dt.datetime(int(f[4]), MES[f[3]], int(f[2] or f[1]))      # el mes y el año escritos son los del último día
    hasta = fin.replace(hour=b)
    if f[2]:
        ini = fin - dt.timedelta(days=1)
        if ini.day != int(f[1]) or b >= a:
            raise NoSegura(f'fechas que no cuadran: {f[0]}')
    else:
        ini = fin
        if b <= a:
            hasta += dt.timedelta(days=1)
    dias = 'LUNES MARTES MIERCOLES JUEVES VIERNES SABADO DOMINGO'.split()
    esc = [d for d in re.findall(r'[A-Z]+', u) if d in dias]
    if esc and esc != [dias[x.weekday()] for x in ([ini, fin] if f[2] else [ini])]:
        raise NoSegura(f'el día de la semana no corresponde a la fecha: {f[0]}')
    desde = ini.replace(hour=a)
    if not dt.timedelta(hours=6) <= hasta - desde <= dt.timedelta(hours=24):
        raise NoSegura(f'vigencia imposible: {desde} a {hasta}')
    return desde, hasta

def cuadros(im):
    """Cuadros de color de la lista: [(y centro, nivel)] en píxeles de la lámina de 1080 x 1440."""
    import numpy as np
    a = np.asarray(im.crop((484, 360, 499, 1262))).astype(int).reshape(-1, 15, 3).mean(1)
    k = np.zeros(len(a), int)
    for n, c in COLOR.items():
        k[np.abs(a - c).max(1) < 40] = n
    r = []; i = 0
    while i < len(k):
        j = i
        while j < len(k) and k[j] == k[i]:
            j += 1
        if k[i] and j - i >= 9:
            r.append((360 + (i + j) / 2, int(k[i])))
        i = j
    return r

def lamina(im, ws, CAN):
    """[(provincia, nombre, nivel)] de una lámina. Coordenadas del recorte: 3 veces la lámina, origen (478, 365)."""
    P = [(478 + x / 3, 365 + (y + h / 2) / 3, w / 3, s) for x, y, w, h, s in ws]
    Q = cuadros(im)
    if not Q:
        return []
    provs = sorted({c.split('|')[0] for c in CAN if not c.startswith('ZONA')})
    filas = []
    for p in sorted(P, key=lambda p: p[1]):
        if filas and p[1] - filas[-1][0] < 9: filas[-1][1].append(p)
        else: filas.append([p[1], [p]])
    marcas, texto_, etiq = [], [], []
    for y, f in filas:
        f.sort()
        izq = [p for p in f if p[0] < 527]; med = [p for p in f if 527 <= p[0] < 915]; der = [p for p in f if p[0] >= 915]
        cerca = min(abs(y - q[0]) for q in Q) < 9
        if der:
            etiq.append((y, nz(' '.join(p[3] for p in der))))
        if izq and not cerca and min(p[0] for p in f) < 500:
            t = nz(' '.join(p[3] for p in f))
            if re.search(r'H[0O]{2}', t):
                continue                                    # subtítulo «GALÁPAGOS (18H00 a 06H00)»
            m = difflib.get_close_matches(t, provs, 1, .8)
            if not m:
                raise NoSegura(f'provincia no reconocida: «{t}»')
            marcas.append((y, m[0]))
        elif med:
            texto_.append((y, ' '.join(p[3] for p in med)))
    r = []
    for i, (qy, n) in enumerate(Q):
        pr = [m for y, m in marcas if y < qy]
        if not pr:
            raise NoSegura('un cuadro de color no tiene provincia')
        fin = min([q[0] for q in Q[i + 1:i + 2]] + [y for y, _ in marcas if y > qy] + [1300])
        t = ' '.join(s for y, s in texto_ if qy - 9 <= y < fin - 9)
        e = [s for y, s in etiq if abs(y - qy) < 9]
        esc = [v for k, v in NIVEL.items() if e and k.upper() in e[0]]
        if esc != [n]:
            raise NoSegura(f'{pr[-1]}: el color (nivel {n}) y la etiqueta «{e[0] if e else ""}» no coinciden')
        t = re.sub(r'\bGral\.', 'Gral', t)
        noms = [x for x in (nz(x) for x in re.split(r'[,.;]', t)) if x]
        if not noms:
            raise NoSegura(f'{pr[-1]}: fila sin cantones')
        r += [(pr[-1], x, n) for x in noms]
    return r

def lee(datos, CAN, ims=None):
    """datos: bytes del PDF. CAN: {clave: (centro x, centro y)}. Devuelve desde, hasta, {clave: (nivel, nota)} y un resumen."""
    from PIL import Image, ImageOps
    if ims is None:
        import pypdf
        ims = []
        for p in pypdf.PdfReader(io.BytesIO(datos)).pages:
            g = [i.image for i in p.images]
            if not g:
                raise NoSegura('una lámina no trae imagen')
            ims.append(max(g, key=lambda i: i.size[0] * i.size[1]).convert('RGB'))
    if len(ims) != 3 or any(abs(i.size[0] / i.size[1] - .75) > .01 for i in ims):
        raise NoSegura(f'formato desconocido: {len(ims)} láminas')
    ims = [i.resize((1080, 1440), Image.LANCZOS) if i.size != (1080, 1440) else i for i in ims]
    rec = [i.crop((478, 365, 1053, 1272)).resize((1725, 2721), Image.BICUBIC) for i in ims] + [i.crop((0, 70, 950, 320)).resize((1900, 500), Image.BICUBIC) for i in ims]
    T = palabras(rec)
    V = set(); fallo = []
    for i, t in enumerate(T[3:]):
        try:
            V.add(vigencia(' '.join(w[4] for w in t)))
        except NoSegura:
            fallo.append(i)
    if fallo:                                               # segundo intento: solo los dos renglones, en negativo y ampliados
        g = lambda i, c, z: ImageOps.invert(ims[i].crop(c).convert('L')).convert('RGB').resize(z, Image.BICUBIC)
        R = palabras([x for i in fallo for x in (g(i, (150, 80, 720, 120), (1710, 120)), g(i, (0, 183, 950, 222), (2850, 117)))])
        V |= {vigencia(' '.join(w[4] for w in R[2 * j] + R[2 * j + 1])) for j in range(len(fallo))}
    if len(V) != 1:
        raise NoSegura(f'las láminas tienen fechas distintas: {sorted(V)}')
    desde, hasta = V.pop()
    niv, partes, vistos = {}, {}, []
    for im, t in zip(ims, T):
        for pr, x, n in lamina(im, t, CAN):
            if x.startswith('TODA LA PROVINCIA'):
                for c in CAN:
                    if c.startswith(pr + '|'):
                        niv[c] = n; vistos.append(c)
                continue
            x = OTROS.get(x, x)
            z = difflib.get_close_matches(x, ZONAS, 1, .88); q = difflib.get_close_matches(x, PARTES, 1, .9)
            if z:
                niv[ZONAS[z[0]]] = n; vistos.append(ZONAS[z[0]]); continue
            propios = {c.split('|')[1]: c for c in CAN if c.startswith(pr + '|')}
            if x not in propios and q:
                partes.setdefault(PARTES[q[0]], []).append((x, n)); continue
            m = [x] if x in propios else difflib.get_close_matches(x, propios, 1, .84)
            if not m:
                raise NoSegura(f'{pr}: nombre no reconocido «{x}»')
            niv[propios[m[0]]] = n; vistos.append(propios[m[0]])
    if len(vistos) != len(set(vistos)):
        raise NoSegura('un cantón aparece dos veces: ' + ', '.join(sorted({v for v in vistos if vistos.count(v) > 1})))
    nota = {}
    nom = {v: k for k, v in NIVEL.items()}
    bon = {'PUNA': 'Puná', 'TENGUEL DE GUAYAQUIL': 'Tenguel', 'TENGUEL': 'Tenguel'}
    for c, l in partes.items():
        if c not in niv:                                    # solo se nombran sectores: vale el nivel más alto
            niv[c] = max(n for _, n in l)
        if any(n != niv[c] for _, n in l):
            nota[c] = '; '.join(f"{bon.get(x, x.title().replace(' De ', ' de '))}: {'tormenta' if n == 4 else 'lluvia ' + nom[n]}" for x, n in l if n != niv[c])
    res = mapa(ims, CAN, niv, {c for c in partes})
    return desde, hasta, {c: (niv.get(c, 0), nota.get(c)) for c in CAN}, res

def mapa(ims, CAN, niv, saltar=()):
    """Compara la lista con el color pintado dentro de cada cantón. Los rótulos tapan parte del mapa: donde no se ve color, no opina."""
    import json, numpy as np
    pts = json.loads((AQUI / 'puntos_pronostico.json').read_text('utf-8'))
    A = [np.asarray(i).astype(int) for i in ims]
    bien, otro, falta = 0, [], []
    for c, p in pts.items():
        if c in saltar or c not in CAN: continue
        x, y = np.array(p).T
        s = np.max([[(np.abs(a[y, x] - k).max(1) < 40).sum() for k in COLOR.values()] for a in A], 0)
        n = niv.get(c, 0); t = s[:3].sum()                   # el gris no cuenta aquí: se confunde con los rótulos
        if n == 0 and t > .5 * len(p) and len(p) >= 8: falta.append(c)
        elif n and n < 4 and t >= 3:
            if s[n - 1] >= .5 * t: bien += 1
            elif s[n - 1] < .25 * t: otro.append(c)
    res = f'el mapa confirma {bien} cantones y contradice {len(otro)}'
    if otro or falta: res += ' (' + ', '.join(otro + [f'{c} sin nombrar' for c in falta]) + ')'
    con = sum(1 for n in niv.values() if 0 < n < 4)
    if falta or len(otro) > 6 or (con >= 20 and bien < .7 * con):
        raise NoSegura(f'la lista y el mapa no coinciden: {res}')
    return res
