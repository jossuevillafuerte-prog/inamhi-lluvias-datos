"""Descarga la advertencia de lluvia vigente y el pronóstico de 12 horas del INAMHI, los lee y actualiza datos/INAMHI_lluvias.xlsx.
Si una lectura no es segura no cambia esos datos: lo deja escrito en datos/estado.json. Horas de Ecuador (UTC-5)."""
import datetime as dt, hashlib, html, json, re, sys, urllib.error, urllib.parse, urllib.request
from pathlib import Path
import openpyxl
import lector_advertencia as A, lector_pronostico as P
from ocr import texto

AQUI = Path(__file__).resolve().parent
EXCEL, ESTADO, SIN_LEER = AQUI / 'datos/INAMHI_lluvias.xlsx', AQUI / 'datos/estado.json', AQUI / 'sin_leer'
URL_ADV = 'https://www.inamhi.gob.ec/pronostico/advertencia.pdf'
URL_PRON = 'https://alertasecuador.gob.ec/infografias/pronostico/pronostico.pdf'
URL_ERFEN = 'https://alertasecuador.gob.ec/el_nino/boletines-emitidos-por-el-nino/'
MESES = 'enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre'.split()
CADA = 5      # horas: sin novedades, la hora de revisión del Excel solo se renueva pasado este tiempo
ahora = lambda: (dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=5)).replace(tzinfo=None, second=0, microsecond=0)
f16 = lambda d: f'{d:%Y-%m-%d %H:%M}'

def baja(url, desde=None):
    cab = {'User-Agent': 'Mozilla/5.0'}
    if desde: cab['If-Modified-Since'] = desde
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=cab), timeout=90) as r:
            return r.read(), r.headers.get('Last-Modified')
    except urllib.error.HTTPError as e:
        if e.code == 304: return None, desde
        raise

def documento(url, est):
    """PDF nuevo o None si es el mismo de la última vez."""
    datos, mod = baja(url, est.get('modificado'))
    if datos is None: return None, None, mod
    if not datos.startswith(b'%PDF') or b'%%EOF' not in datos[-2048:]:
        raise ValueError(f'la descarga no es un PDF completo ({len(datos)} bytes)')
    h = hashlib.sha256(datos).hexdigest()
    return (None if h == est.get('huella') else datos), h, mod

def reescribe(hoja, filas, fechas):
    hoja.delete_rows(2, hoja.max_row)
    for r in filas: hoja.append(r)
    for r in hoja.iter_rows(min_row=2, min_col=fechas[0], max_col=fechas[1]):
        for c in r: c.number_format = 'yyyy-mm-dd hh:mm:ss'

def indicador(wb, clave, valor, texto):
    h = wb['IN_Indicadores']
    for r in h.iter_rows(min_row=2):
        if r[0].value == clave:
            r[1].value, r[2].value = valor, texto; return
    h.append([clave, valor, texto])

def advertencia(wb, datos, CAN):
    n, d, h, filas, res, _ = A.lee(datos)
    k = A.clave(n, d)
    if {f[0] for f in filas} != set(CAN): raise A.NoSegura(f'N.º {n}: los cantones leídos no coinciden con la lista')
    adv = {r[0]: r for r in wb['IN_Advertencias'].iter_rows(min_row=2, values_only=True) if r[0] is not None}
    otras = [r for q, r in adv.items() if q != k]
    if any((q[0] < k) != (q[2] < d) for q in otras): raise A.NoSegura(f'N.º {n}: su fecha ({d:%Y-%m-%d}) no va en orden con las demás')
    et = f'N.º {n} · {d.day} de {MESES[d.month - 1]}' + (f' de {d.year}' if d.year != A.ANIO0 else '')
    nuevo = sorted(otras + [(k, et, d, h, True, True)], key=lambda r: r[0])
    niv = [r for r in wb['IN_Nivel'].iter_rows(min_row=2, values_only=True) if r[0] is not None and r[0] != k] + [(k, *f) for f in filas]
    reescribe(wb['IN_Advertencias'], nuevo, (3, 4))
    N = wb['IN_Nivel']; N.delete_rows(2, N.max_row)
    for r in sorted(niv, key=lambda r: r[0]): N.append(r)
    indicador(wb, 'Faltantes', None, A.faltantes([r[0] for r in nuevo]))
    return {'numero': n, 'desde': f16(d), 'hasta': f16(h), 'lectura': res}

def pronostico(wb, datos, CAN):
    d, h, niv, res = P.lee(datos, CAN)
    H = wb['IN_Pron12']; ant = H.cell(2, 4).value
    if ant and d < ant: raise P.NoSegura(f'el publicado ({f16(d)}) es anterior al guardado ({f16(ant)})')
    reescribe(H, [(c, n, nota, d, h) for c, (n, nota) in niv.items()], (4, 5))
    c = [sum(1 for n, _ in niv.values() if n == k) for k in range(5)]
    return {'desde': f16(d), 'hasta': f16(h), 'lectura': f'tormenta {c[4]}, fuerte {c[3]}, moderada {c[2]}, leve {c[1]}, sin mencionar {c[0]}; {res}'}

def es_advertencia(datos):
    """La SNGR pone a veces la advertencia vigente en el enlace del pronóstico."""
    import io, pypdf
    from PIL import Image
    g = [i.image for i in pypdf.PdfReader(io.BytesIO(datos)).pages[0].images]
    return bool(g) and re.search(r'\bN[oOº°]\.?\s*\d{1,3}\b.*DESDE:', texto(max(g, key=lambda i: i.size[0] * i.size[1]).convert('RGB').resize((1080, 1440), Image.BICUBIC)), re.S) is not None

def fecha_erfen(u):
    n = urllib.parse.unquote(u).rsplit('/', 1)[-1].lower()
    try:
        if m := re.search(r'(20\d\d)(\d\d)(\d\d)', n): return dt.datetime(int(m[1]), int(m[2]), int(m[3]))
        if m := re.search(r'(\d\d)(\d\d)(20\d\d)', n): return dt.datetime(int(m[3]), int(m[2]), int(m[1]))
        if m := re.search(r'(\d{1,2})-de-(\w+)-de-(20\d\d)', n): return dt.datetime(int(m[3]), MESES.index(m[2]) + 1, int(m[1]))
    except ValueError: pass

def erfen(wb):
    t = baja(URL_ERFEN)[0].decode('utf-8', 'ignore')
    S = [(fecha_erfen(u), u) for u in map(html.unescape, re.findall(r'href="([^"]+\.pdf)"', t)) if 'erfen' in u.lower() and fecha_erfen(u)]
    if not S: raise ValueError('no se encontraron informes del ERFEN en la página de la SNGR')
    f, u = max(S)
    indicador(wb, 'ErfenUltimo', (f - dt.datetime(1899, 12, 30)).days, u)
    return {'fecha': f'{f:%Y-%m-%d}', 'enlace': u}

def main():
    CAN = {k: tuple(v) for k, v in json.loads((AQUI / 'cantones.json').read_text('utf-8')).items()}
    est = json.loads(ESTADO.read_text('utf-8')) if ESTADO.exists() else {}
    wb = openpyxl.load_workbook(EXCEL)
    avisos, cambio, t = [], False, ahora()
    for nom, url, leer in (('advertencia', URL_ADV, advertencia), ('pronostico', URL_PRON, pronostico)):
        e = est.setdefault(nom, {})
        try:
            datos, h, mod = documento(url, e)
            if datos is not None:
                try:
                    if nom == 'pronostico' and es_advertencia(datos):
                        a = est['advertencia']
                        if h != a.get('huella'):
                            a.update(advertencia(wb, datos, CAN), sin_leer=None, huella=h)
                        e.update(sin_leer=None, nota=f"El {f16(t)} el enlace del pronóstico tenía la advertencia N.º {a.get('numero')}")
                        print(nom, e['nota'])
                    else:
                        e.update(leer(wb, datos, CAN), sin_leer=None); e.pop('nota', None)
                        print(nom, 'NUEVO', e['lectura'])
                except (A.NoSegura, P.NoSegura) as x:
                    SIN_LEER.mkdir(exist_ok=True); (SIN_LEER / f'{nom}_{t:%Y%m%d_%H%M}.pdf').write_bytes(datos)
                    e['sin_leer'] = str(x)
                e['huella'] = h; cambio = True
            else: print(nom, 'sin cambios')
            e['modificado'] = mod
        except Exception as x:      # fallo de red o del programa: se reintenta en la próxima vuelta
            avisos.append(f'{nom}: {type(x).__name__}: {x}')
        if e.get('sin_leer'): avisos.append(f"{nom}: publicado pero sin leer: {e['sin_leer']}")
    try:
        x = erfen(wb); cambio |= x != est.get('erfen'); est['erfen'] = x
    except Exception as x: avisos.append(f'erfen: {type(x).__name__}: {x}')
    s = est['advertencia'].get('sin_leer')
    indicador(wb, 'SinLeer', 1 if s else 0, s)
    if not any(a.startswith('advertencia: ') and 'sin leer' not in a for a in avisos): est['revisado'] = f16(t)
    ant = est.get('excel_actualizado')
    if cambio or not ant or (est.get('revisado') == f16(t) and t - dt.datetime.strptime(ant, '%Y-%m-%d %H:%M') >= dt.timedelta(hours=CADA)):
        if 'revisado' in est:
            r = dt.datetime.strptime(est['revisado'], '%Y-%m-%d %H:%M')
            indicador(wb, 'UltimaRevision', round((r - dt.datetime(1899, 12, 30)).total_seconds() / 86400, 6), est['revisado'])
        wb.save(EXCEL); b = EXCEL.read_bytes()
        est.update(excel_actualizado=f16(t), excel_bytes=len(b), excel_sha256=hashlib.sha256(b).hexdigest())
        guardar = True
    else: guardar = avisos != est.get('avisos')
    est['avisos'] = avisos
    if guardar: ESTADO.write_text(json.dumps(est, ensure_ascii=False, indent=1), 'utf-8')
    print(json.dumps(est, ensure_ascii=False, indent=1))

if __name__ == '__main__':
    sys.exit(main())
