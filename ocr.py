"""Reconocimiento de texto. Con OCR=windows usa el de Windows; con OCR=tesseract, Tesseract en español."""
import os, re, subprocess, tempfile
from pathlib import Path

AQUI = Path(__file__).resolve().parent
MOTOR = os.environ.get('OCR', 'windows' if os.name == 'nt' else 'tesseract')

def _windows(ps1, rutas):
    ps = os.path.join(os.environ.get('SystemRoot', r'C:\Windows'), r'System32\WindowsPowerShell\v1.0\powershell.exe')
    lista = ','.join("'" + x.replace("'", "''") + "'" for x in rutas)
    r = subprocess.run([ps, '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass', '-Command',
                        f"& '{AQUI / ps1}' -f {lista}"], capture_output=True, timeout=180)
    t = r.stdout.decode('utf-8', 'ignore')
    if t.count('=== ') != len(rutas):
        raise RuntimeError('el reconocimiento de texto no respondió: ' + r.stderr.decode('utf-8', 'ignore')[:300])
    return t

def _tesseract(ruta, modo, *formato):
    r = subprocess.run(['tesseract', ruta, 'stdout', '-l', 'spa', '--psm', modo, *formato], capture_output=True, timeout=180)
    if r.returncode:
        raise RuntimeError('Tesseract falló: ' + r.stderr.decode('utf-8', 'ignore')[:300])
    return r.stdout.decode('utf-8', 'ignore')

def palabras(ims):
    """[[(x, y, ancho, alto, palabra)]] por imagen."""
    with tempfile.TemporaryDirectory() as d:
        rutas = []
        for i, im in enumerate(ims):
            rutas.append(os.path.join(d, f'{i}.png')); im.save(rutas[-1])
        S = []
        if MOTOR == 'windows':
            for l in _windows('leer_posiciones.ps1', rutas).splitlines():
                if l.startswith('=== '): S.append([])
                elif l.count('\t') == 4 and S:
                    x, y, w, h, s = l.split('\t'); S[-1].append((int(x), int(y), int(w), int(h), s))
        else:
            for r in rutas:
                c = [l.split('\t') for l in _tesseract(r, '6', 'tsv').splitlines()[1:]]
                S.append([(*map(int, f[6:10]), f[11]) for f in c if len(f) == 12 and f[0] == '5' and re.search(r'\w', f[11])])
    return S

def texto(im):
    """Texto del encabezado de una advertencia (lámina de 1080 x 1440)."""
    from PIL import Image, ImageOps
    c = im.crop((0, 20, 1080, 420))
    with tempfile.TemporaryDirectory() as d:
        r = os.path.join(d, 'enc.png')
        if MOTOR == 'windows':
            c.resize((2160, 800), Image.BICUBIC).save(r)
            return _windows('leer_texto.ps1', [r])
        g = c.convert('L'); T = []
        for x, m in ((g, '4'), (ImageOps.invert(g), '11')):      # dos lecturas distintas: deben dar el mismo número y las mismas fechas
            x.resize((2160, 800), Image.BICUBIC).save(r)
            T.append(re.sub(r'\bN[^\w\s]{0,2}\s*(\d{1,3})\b', r'N° \1', _tesseract(r, m)))
    clave = lambda t: (re.findall(r'N° (\d+)', t)[:1], [re.sub(r'\s+', ' ', x) for x in re.findall(r'(?:DESDE|HASTA):.*?20\d\d', t, re.S)])
    return T[0] if clave(T[0]) == clave(T[1]) else ''
