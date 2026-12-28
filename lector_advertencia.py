"""Lee una advertencia de lluvia del INAMHI: número, vigencia y nivel por cantón. Lanza NoSegura si algo no cuadra."""
import datetime as dt, io, re
import lector_mapa as L
from ocr import texto

ANIO0 = 2026

class NoSegura(Exception):
    """La lectura no cumple los controles: hay que revisarla a mano."""

def lee(datos):
    """Número, vigencia y nivel de cada cantón. Lanza NoSegura si algo no cuadra."""
    import numpy as np, pypdf
    from PIL import Image, ImageDraw
    ims = [i.image for i in pypdf.PdfReader(io.BytesIO(datos)).pages[0].images]
    if not ims:
        raise NoSegura('la primera página no trae el mapa como imagen')
    im = max(ims, key=lambda i: i.size[0] * i.size[1]).convert('RGB').resize((1080, 1440))
    t = texto(im)
    num = re.search(r'\bN[oOº°]\.?\s*(\d{1,3})\b', t)
    if not num:
        raise NoSegura('no se pudo leer el número')
    n = int(num[1])
    try:
        d, h = (L.fecha(re.search(c + r':(.*?20\d\d)', t, re.S)[1]) for c in ('DESDE', 'HASTA'))
    except Exception:
        raise NoSegura(f'N.º {n}: no se pudieron leer las fechas de vigencia')
    if not dt.timedelta(hours=6) <= h - d <= dt.timedelta(days=10):
        raise NoSegura(f'N.º {n}: vigencia imposible ({d} a {h})')
    if d > (dt.datetime.utcnow() - dt.timedelta(hours=5)) + dt.timedelta(days=10):
        raise NoSegura(f'N.º {n}: la vigencia empieza demasiado lejos ({d})')
    p = im.resize((540, 720), Image.NEAREST)
    k, _ = L.clases(np.array(p), True)
    k[:int(.29 * k.shape[0])] = 0
    if (k > 0).sum() < 5000:
        raise NoSegura(f'N.º {n}: no se reconoce el mapa de colores')
    v, s, hh, M, g = L.ajusta(k)
    tot = hh.sum(1).clip(1); niv = hh.argmax(1); pur = hh.max(1) / tot
    cel = L.rayado(im, True)[:M.shape[0], :M.shape[1]]
    m = len(L.C) + 1
    inu = np.bincount(M[cel & (M > 0)], minlength=m)[1:] / np.bincount(M.ravel(), minlength=m)[1:].clip(1)
    try:
        gal = L.galapagos(k, g, *p.size)
    except ValueError:      # no encontró las islas en su sitio
        gal = {}
    claros, dudosos, nulos = int((pur >= .8).sum()), int((pur < .7).sum()), int((niv == 0).sum())
    ctl = im.copy(); q = ImageDraw.Draw(ctl)          # imagen de control: silueta usada sobre el mapa original
    for c in L.C:
        for a in c[2]:
            if len(a) > 2:
                r = [((x * v[0] + v[2]) * 2, (y * v[1] + v[3]) * 2) for x, y in a]
                q.line(r + [r[0]], fill=(0, 0, 255))
    res = f'ajuste {s:.3f}, claros {claros}, dudosos {dudosos}, Galápagos {len(gal)}'
    if s < .72 or claros < 190 or dudosos > 20 or nulos > 5 or len(gal) != 3:
        e = NoSegura(f'N.º {n}: la lectura del mapa no es segura ({res})'); e.control = ctl; raise e
    if not (niv < 5).any():
        e = NoSegura(f'N.º {n}: ningún cantón tiene nivel'); e.control = ctl; raise e
    f = []; z = 0
    for i, c in enumerate(L.C):
        if c[0]:
            pr = 'SANTO DOMINGO DE LOS TSACHILAS' if L.nz(c[1]) == 'SANTO DOMINGO' or L.nz(c[0]) == 'LA CONCORDIA' else L.nz(c[1])
            f.append([f'{pr}|{L.nz(c[0])}', int(niv[i]) % 5, bool(round(float(pur[i]), 3) < .7), bool(round(float(inu[i]), 3) >= .5)])
        else:
            z += 1; f.append([f'ZONA|{z}', int(niv[i]) % 5, False, False])
    f += [[f'GALAPAGOS|{L.nz(a)}', int(b) % 5, False, False] for a, b in gal.items()]
    return n, d, h, f, res, ctl

def clave(n, d):
    """En enero puede salir todavía una advertencia con la numeración del año anterior."""
    anio = d.year - (d.month == 1 and n > 60)
    return 1000 * (anio - ANIO0) + n

def faltantes(nums):
    por = {}
    for k in nums:
        por.setdefault(ANIO0 + k // 1000, set()).add(k % 1000)
    f = [(a, i) for a, s in sorted(por.items()) for i in range(1 if a > ANIO0 and min(s) <= 20 else min(s), max(s)) if i not in s]
    t = [f'{i}' if len(por) == 1 else f'{i} de {a}' for a, i in f]
    if not t:
        return None
    return f'Falta la advertencia {t[0]}.' if len(t) == 1 else f"Faltan las advertencias {', '.join(t[:-1])} y {t[-1]}."

