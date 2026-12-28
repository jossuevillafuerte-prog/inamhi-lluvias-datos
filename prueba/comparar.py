"""Lee los PDF de muestra y compara con las lecturas ya revisadas (datos/INAMHI_lluvias.xlsx)."""
import sys, json, time, traceback; from pathlib import Path
R = Path(__file__).resolve().parent; sys.path.insert(0, str(R.parent))
import openpyxl, lector_advertencia as A, lector_pronostico as P
wb = openpyxl.load_workbook(R.parent / 'datos/INAMHI_lluvias.xlsx'); mal = 0
V = {r[0]: r for r in wb['IN_Advertencias'].iter_rows(min_row=2, values_only=True)}
CAN = {k: tuple(v) for k, v in json.loads((R.parent / 'cantones.json').read_text('utf-8')).items()}
for p in sorted(R.glob('*.pdf')):
    t = time.time()
    try:
        if p.name.startswith('PRON'):
            d, h, niv, res = P.lee(p.read_bytes(), CAN)
            g = {r[0]: r[1:] for r in wb['IN_Pron12'].iter_rows(min_row=2, values_only=True)}
            dif = [c for c in CAN if g[c] != (*niv[c], d, h)]
        else:
            n, d, h, f, res, _ = A.lee(p.read_bytes()); k = A.clave(n, d)
            g = {r[1]: r[2:] for r in wb['IN_Nivel'].iter_rows(min_row=2, values_only=True) if r[0] == k}
            dif = [x[0] for x in f if x[1] != g[x[0]][0]] + ([] if V[k][2:4] == (d, h) else [f'VIGENCIA {d} {h} / {V[k][2:4]}'])
        print(p.name, 'IGUAL' if not dif else f'{len(dif)} DIFERENCIAS {dif[:8]}', '|', res, f'| {time.time() - t:.0f} s'); mal |= bool(dif)
    except Exception as e:
        mal = 1; print(p.name, 'FALLO', type(e).__name__, e)
sys.exit(mal)
