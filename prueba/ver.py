import io, sys, subprocess, pypdf; from pathlib import Path; from PIL import Image, ImageOps
for p in sorted(Path('prueba').glob('*[aA]*VERT*.pdf')) + sorted(Path('prueba').glob('Adv*.pdf')):
    im = max((i.image for i in pypdf.PdfReader(p).pages[0].images), key=lambda i: i.size[0]*i.size[1]).convert('RGB').resize((1080,1440))
    c = im.crop((0,20,1080,420))
    for nom, x in (('color', c), ('gris', c.convert('L')), ('neg', ImageOps.invert(c.convert('L')))):
        x.resize((2160,800), Image.BICUBIC).save('/tmp/e.png')
        for m in ('4','6','11'):
            t = subprocess.run(['tesseract','/tmp/e.png','stdout','-l','spa','--psm',m],capture_output=True).stdout.decode()
            print('@@', p.name, nom, m, '|', ' / '.join(l for l in t.splitlines() if l.strip())[:330])
