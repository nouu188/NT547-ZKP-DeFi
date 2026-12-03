"""Text-fit QA without a renderer: wrap every paragraph with real Montserrat metrics and compare
the needed height with each text box's height. Prints boxes whose text would overflow."""
import sys
from PIL import ImageFont
from pptx import Presentation
from pptx.util import Emu

VF = "/home/devmate/.local/share/fonts/montserrat/Montserrat-VF.ttf"
_cache = {}


def font(pt, bold):
    key = (pt, bold)
    if key not in _cache:
        f = ImageFont.truetype(VF, size=int(round(pt * 10)))  # 10x for precision (units: 1/10 pt)
        try:
            f.set_variation_by_name("Bold" if bold else "Regular")
        except Exception:
            pass
        _cache[key] = f
    return _cache[key]


def width_pt(text, pt, bold):
    return font(pt, bold).getlength(text) / 10.0


def para_lines(runs, box_w_pt):
    """Greedy word wrap across runs with different sizes/weights; returns (lines, max_pt)."""
    words = []
    for text, pt, bold, sup in runs:
        eff = pt * (0.65 if sup else 1.0)
        for i, w in enumerate(text.split(" ")):
            words.append((w, eff, bold, i > 0 or text.startswith(" ")))
    lines, cur = 1, 0.0
    max_pt = max((r[1] for r in runs), default=12)
    for w, pt, bold, space in words:
        ww = width_pt(w, pt, bold)
        sp = width_pt(" ", pt, bold) if (space and cur > 0) else 0
        if cur > 0 and cur + sp + ww > box_w_pt:
            lines += 1
            cur = ww
        else:
            cur += sp + ww
    return lines, max_pt


def main(path):
    prs = Presentation(path)
    bad = 0
    for si, slide in enumerate(prs.slides, 1):
        for sh in slide.shapes:
            if not sh.has_text_frame or not sh.text_frame.text.strip():
                continue
            tf = sh.text_frame
            bp = tf._txBody.find("{http://schemas.openxmlformats.org/drawingml/2006/main}bodyPr")
            l = int(bp.get("lIns", 91440)); r = int(bp.get("rIns", 91440))
            t = int(bp.get("tIns", 45720)); b = int(bp.get("bIns", 45720))
            w_pt = Emu(sh.width - l - r).pt
            h_pt = Emu(sh.height - t - b).pt
            need = 0.0
            for p in tf.paragraphs:
                runs = []
                for rr in p.runs:
                    pt = rr.font.size.pt if rr.font.size else 18
                    sup = rr._r.find("{http://schemas.openxmlformats.org/drawingml/2006/main}rPr")
                    is_sup = sup is not None and sup.get("baseline") not in (None, "0")
                    runs.append((rr.text, pt, bool(rr.font.bold), is_sup))
                if not runs:
                    need += 12
                    continue
                indent = 27 if p._p.pPr is not None and p._p.pPr.get("marL") else 0
                n, mp = para_lines(runs, w_pt - indent)
                spc = p.space_after.pt if p.space_after is not None else 0
                need += n * mp * 1.22 + spc
            if need > h_pt * 1.02:
                bad += 1
                print(f"slide {si}: '{sh.name}' needs {need:.0f}pt, box {h_pt:.0f}pt "
                      f"({sh.text_frame.text[:60]!r})")
    print("overflow candidates:", bad)


if __name__ == "__main__":
    main(sys.argv[1])
