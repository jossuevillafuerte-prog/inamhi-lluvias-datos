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

def _tesseract(ruta, *formato):
    r = subprocess.run(['tesseract', ruta, 'stdout', '-l', 'spa', '--psm', '6' if formato else '4', *formato], capture_output=True, timeout=180)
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
                c = [l.split('\t') for l in _tesseract(r, 'tsv').splitlines()[1:]]
                S.append([(*map(int, f[6:10]), f[11]) for f in c if len(f) == 12 and f[0] == '5' and re.search(r'\w', f[11])])
    return S

def texto(im):
    """Texto del encabezado de una advertencia (lámina de 1080 x 1440)."""
    from PIL import Image
    with tempfile.TemporaryDirectory() as d:
        r = os.path.join(d, 'enc.png')
        im.crop((0, 20, 1080, 420)).resize((2160, 800), Image.BICUBIC).save(r)
        return _windows('leer_texto.ps1', [r]) if MOTOR == 'windows' else _tesseract(r)
