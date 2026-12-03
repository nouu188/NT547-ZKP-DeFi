"""Export the Vietnamese speaker script (notes_vi.py) to Markdown and a printable PDF (XeLaTeX, Inter)."""
import os
import subprocess
from notes_vi import SLIDES

HERE = os.path.dirname(os.path.abspath(__file__))
OUT_DIR = os.path.dirname(HERE)          # slides/
TITLE = "Lời thuyết trình — Báo cáo tiến độ NT547, Nhóm 10"
DECK = "slides/NT547_Nhom10_BaoCaoTienDo.pptx"


def md():
    total = sum(d["time"] for d in SLIDES)
    L = [f"# {TITLE}", "", f"Bộ slide: `{DECK}` (10 slide) · Tổng thời lượng: khoảng {total // 60} phút {total % 60} giây", ""]
    for i, d in enumerate(SLIDES, 1):
        L += [f"## Slide {i} — {d['title']}  *(≈ {d['time']} giây)*", "",
              f"**Trên slide:** {d['on_slide']}", "", f"**Lời nói:** {d['say']}", ""]
        if d["numbers"]:
            L += ["**Số cần nhấn mạnh:** " + "; ".join(d["numbers"]), ""]
        if d["transition"]:
            L += [f"**Chuyển ý:** *{d['transition']}*", ""]
    path = os.path.join(OUT_DIR, "LOI-THUYET-TRINH-vi.md")
    open(path, "w", encoding="utf-8").write("\n".join(L))
    return path


def tex_escape(s):
    rep = {"\\": r"\textbackslash{}", "&": r"\&", "%": r"\%", "$": r"\$", "#": r"\#", "_": r"\_", "{": r"\{", "}": r"\}",
           "~": r"\textasciitilde{}", "^": r"\textasciicircum{}"}
    return "".join(rep.get(c, c) for c in s)


def pdf():
    total = sum(d["time"] for d in SLIDES)
    body = []
    for i, d in enumerate(SLIDES, 1):
        body.append(r"\section*{Slide %d — %s \hfill {\normalsize\color{muted}$\approx$ %d giây}}" % (i, tex_escape(d["title"]), d["time"]))
        body.append(r"\noindent{\color{muted}\textbf{Trên slide:} %s}\par\medskip" % tex_escape(d["on_slide"]))
        body.append(r"\begin{tcolorbox}[colback=say,colframe=say,boxrule=0pt,arc=3pt,left=8pt,right=8pt,top=6pt,bottom=6pt]%s\end{tcolorbox}" % tex_escape(d["say"]))
        if d["numbers"]:
            body.append(r"\noindent\textbf{Số cần nhấn mạnh:} " + "; ".join(tex_escape(n) for n in d["numbers"]) + r"\par")
        if d["transition"]:
            body.append(r"\noindent\textbf{Chuyển ý:} \emph{%s}\par" % tex_escape(d["transition"]))
    doc = r"""\documentclass[11pt,a4paper]{article}
\usepackage[margin=2cm]{geometry}
\usepackage{fontspec}\setmainfont{Inter}
\usepackage{xcolor}\usepackage[most]{tcolorbox}\usepackage{titlesec}
\definecolor{say}{HTML}{EEF4FB}\definecolor{muted}{HTML}{5B6474}\definecolor{navy}{HTML}{16233F}
\titleformat*{\section}{\large\bfseries\color{navy}}
\titlespacing*{\section}{0pt}{14pt}{6pt}
\setlength{\parindent}{0pt}
\pagestyle{plain}
\begin{document}
{\LARGE\bfseries\color{navy} %s\par}\medskip
{\color{muted} Bộ slide: \texttt{%s} (10 slide) \textbullet\ Tổng thời lượng: khoảng %d phút %d giây\par}
{\color{muted} Duong Phuoc Thinh (23521497) \textbullet\ Cao Trinh Thinh (23521493) \textbullet\ GVHD: Tran Tuan Dung\par}
\medskip\hrule\medskip
%s
\end{document}
""" % (tex_escape(TITLE), tex_escape(DECK), total // 60, total % 60, "\n".join(body))
    tex = os.path.join(OUT_DIR, "LOI-THUYET-TRINH-vi.tex")
    open(tex, "w", encoding="utf-8").write(doc)
    subprocess.run(["latexmk", "-xelatex", "-interaction=nonstopmode", "LOI-THUYET-TRINH-vi.tex"], cwd=OUT_DIR,
                   check=True, capture_output=True)
    return tex.replace(".tex", ".pdf")


if __name__ == "__main__":
    print(md()); print(pdf())
