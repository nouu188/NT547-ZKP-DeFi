"""Figures for the Vietnamese PPTX deck (template style: light cards, blue borders, orange = new).

Outputs (PNG, 300 dpi) in slides/pptx/figs/:
  fig_method.png   pipeline, aspect 10.79 x 3.00 in (template slide 'Tong quan phuong phap')
  fig_results.png  reproduced vs reported prover time, 6.60 x 4.30 in (template slide 'Ket qua chinh')
  qr_paper.png     QR code to the paper's USENIX page
Data for fig_results: paper Table 2 (notes/research/sridhar-table2.md) and the authors' artifact run
(code/artifact/results/summary.csv), sigmoid rows, per-call prove time in ms.
"""
import csv
import pathlib

import matplotlib
matplotlib.use("Agg")
import matplotlib.font_manager as fm
import matplotlib.ticker
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch

ROOT = pathlib.Path(__file__).resolve().parents[2]
OUT = pathlib.Path(__file__).resolve().parent / "figs"
OUT.mkdir(exist_ok=True)
for w in ("Regular", "Bold", "Italic"):
    fm.fontManager.addfont(f"/usr/share/fonts/truetype/lato/Lato-{w}.ttf")
plt.rcParams.update({"font.family": "Lato", "font.size": 13, "axes.spines.top": False, "axes.spines.right": False})

INK = "#1E2433"; BLUE = "#1A8FDB"; BORDER = "#5E8FC6"; CARD = "#F4F7FB"; ORANGE = "#E8871E"
GREY = "#B4BAC4"; MUTED = "#6B7280"; GREEN_BG = "#EEF7F3"; GREEN = "#2E9D74"


def box(ax, x, y, w, h, title, sub, fc=CARD, ec=BORDER, tc=INK, bold_color=None):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0,rounding_size=0.12",
                                fc=fc, ec=ec, lw=1.6))
    ax.text(x + w / 2, y + h / 2 + 0.13, title, ha="center", va="center", fontsize=13.5,
            fontweight="bold", color=bold_color or tc)
    ax.text(x + w / 2, y + h / 2 - 0.20, sub, ha="center", va="center", fontsize=11, color=tc)


def arrow(ax, x1, y1, x2, y2, color=INK, style="-|>", ls="-"):
    ax.add_patch(FancyArrowPatch((x1, y1), (x2, y2), arrowstyle=style, mutation_scale=14,
                                 color=color, lw=1.4, linestyle=ls))


def fig_method():
    fig = plt.figure(figsize=(10.79, 3.0), dpi=300)
    ax = fig.add_axes([0, 0, 1, 1]); ax.set_xlim(0, 10.79); ax.set_ylim(0, 3.0); ax.axis("off")
    # 1 input
    box(ax, 0.10, 1.40, 1.85, 0.85, "Hàm cần tính", "eˣ, ln x, √x, σ(x)")
    # 2 IR + optimizer (new, orange)
    box(ax, 2.35, 1.40, 2.15, 0.85, "Mô tả + bộ tối ưu", "chọn s, d theo hệ", fc=ORANGE, ec=ORANGE, tc="white")
    arrow(ax, 1.95, 1.825, 2.35, 1.825)
    # 3 three outputs
    ys = [2.17, 1.33, 0.49]
    labels = [("Tham chiếu Python", "tính chính xác"), ("Circom → Groth16", "ràng buộc R1CS"),
              ("Noir → UltraHonk", "cổng UltraHonk")]
    for yy, (t, s) in zip(ys, labels):
        box(ax, 5.05, yy, 2.25, 0.68, t, s)
        arrow(ax, 4.50, 1.825, 5.05, yy + 0.34)
    # 4 measure / check
    box(ax, 7.95, 1.40, 2.70, 0.85, "Kiểm tra chéo và đo", "34/34 mạch khớp; sai số, chi phí",
        fc=GREEN_BG, ec=GREEN)
    for yy in ys:
        arrow(ax, 7.30, yy + 0.34, 7.95, 1.825)
    # callout for the new part
    ax.add_patch(FancyBboxPatch((0.10, 0.12), 4.40, 0.55, boxstyle="round,pad=0,rounding_size=0.1",
                                fc="#FFF6EC", ec=ORANGE, lw=1.3))
    ax.text(2.30, 0.395, "Điểm mới: chọn phương pháp riêng cho từng hệ chứng minh",
            ha="center", va="center", fontsize=10.5, color=INK)
    arrow(ax, 3.42, 1.40, 3.42, 0.67, color=ORANGE, ls="--")
    fig.savefig(OUT / "fig_method.png", dpi=300)
    plt.close(fig)


def fig_results():
    paper = {("lookup", 16): 1.05, ("poly", 16): 1.00, ("pade", 16): 0.98, ("gl_quad", 16): 1.09,
             ("lookup", 32): 1.48, ("poly", 32): 1.21, ("pade", 32): 1.03, ("gl_quad", 32): 1.26}
    ours = {}
    with open(ROOT / "code/artifact/results/summary.csv") as fh:
        for r in csv.DictReader(fh):
            if r["function"] == "sigmoid":
                ours[(r["method"], int(r["log_scale"]))] = float(r["median_prove_ms_per_call"])
    order = [("lookup", "Bảng tra"), ("poly", "Taylor"), ("pade", "Padé"), ("gl_quad", "G–L")]
    fig, ax = plt.subplots(figsize=(6.6, 4.3), dpi=300)
    xs, labels = [], []
    x = 0.0
    w = 0.36
    for bits in (16, 32):
        for key, name in order:
            p, o = paper[(key, bits)], ours[(key, bits)]
            ax.bar(x - w / 2, p, w, color=GREY, label="Bài báo" if not xs else None)
            ax.bar(x + w / 2, o, w, color=BLUE, label="Nhóm tái lập" if not xs else None)
            ax.text(x - w / 2, p + 0.02, f"{p:.2f}".replace(".", ","), ha="center", va="bottom", fontsize=8.5, color=MUTED)
            ax.text(x + w / 2, o + 0.02, f"{o:.2f}".replace(".", ","), ha="center", va="bottom", fontsize=8.5, color=INK)
            xs.append(x); labels.append(name)
            x += 1.0
        x += 0.5
    ax.set_xticks(xs); ax.set_xticklabels(labels, fontsize=11)
    ax.set_ylabel("ms / lần chứng minh", fontsize=12, color=INK)
    ax.set_ylim(0, 2.0)
    ax.yaxis.set_major_locator(matplotlib.ticker.MultipleLocator(0.5))
    ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{v:.1f}".replace('.', ',')))
    ax.text(1.5, 1.66, "16 bit", ha="center", fontsize=12, fontweight="bold", color=INK)
    ax.text(6.0, 1.66, "32 bit", ha="center", fontsize=12, fontweight="bold", color=INK)
    ax.legend(frameon=False, loc="upper left", bbox_to_anchor=(0.0, 1.02), ncol=2, fontsize=11)
    ax.tick_params(colors=INK)
    ax.set_title("σ(x), mã nguồn của tác giả, trung vị 5 lần", fontsize=12, color=MUTED, pad=8)
    fig.tight_layout()
    fig.savefig(OUT / "fig_results.png", dpi=300)
    plt.close(fig)


def qr():
    import qrcode
    img = qrcode.make("https://www.usenix.org/conference/usenixsecurity26/presentation/sridhar", border=1, box_size=12)
    img.save(OUT / "qr_paper.png")


if __name__ == "__main__":
    fig_method(); fig_results(); qr()
    print("ok", sorted(p.name for p in OUT.iterdir()))
