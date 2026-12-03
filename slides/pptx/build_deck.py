"""Build the Vietnamese 10-slide deck from the UIT template (Slide_Template.pptx).

Keeps template slides 1,2,5,6,8,10,11,13,15,16 (title, paper-in-one-slide, problem, RQ, method, setup,
results, two-column, summary, closing), fills them in Vietnamese, replaces the example figures, adds a
QR code. All numbers come from notes/findings.md.
Run:  python3 build_deck.py   (needs tpl.pptx and figs/ produced by make_pptx_figures.py)
"""
import os
import re
import shutil
import subprocess
import unicodedata
import zipfile
from defusedxml import minidom

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = "/home/devmate/.claude/skills/synced/db213493-ed9f-4331-b8d8-dddf3bead9bf_6e23f792-1859-4903-8768-28dee732f412/pptx"
SRC = os.path.join(HERE, "tpl.pptx")
UN = os.path.join(HERE, "deck_un")
OUT = os.path.join(HERE, "NT547_Nhom10_BaoCaoTienDo.pptx")
KEEP = [1, 2, 5, 6, 8, 10, 11, 13, 15, 16]
GLOSS = None  # slide number of the added glossary slide
INK, ORANGE, BLUE, MUTED = "1E2433", "E8871E", "1A8FDB", "5B6474"
EMU = 914400

# ------------------------------------------------------------------ helpers
def esc(t):
    return t.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def R(text, b=False, i=False, color=INK, sup=False, sz=None):
    return dict(text=text, b=b, i=i, color=color, sup=sup, sz=sz)


def run_xml(r, sz):
    a = f' lang="vi-VN" sz="{r["sz"] or sz}" b="{1 if r["b"] else 0}"'
    if r["i"]:
        a += ' i="1"'
    if r["sup"]:
        a += ' baseline="30000"'
    return (f'<a:r><a:rPr{a} dirty="0"><a:solidFill><a:srgbClr val="{r["color"]}"/></a:solidFill>'
            f'<a:latin typeface="Montserrat"/><a:cs typeface="Montserrat"/></a:rPr><a:t>{esc(r["text"])}</a:t></a:r>')


def para_xml(runs, sz, algn="l", bullet=None, spc=400):
    if bullet == "dot":
        ppr = (f'<a:pPr marL="285750" indent="-285750" algn="{algn}"><a:spcAft><a:spcPts val="{spc}"/></a:spcAft>'
               '<a:buFont typeface="Arial"/><a:buChar char="&#8226;"/></a:pPr>')
    elif bullet == "num":
        ppr = (f'<a:pPr marL="342900" indent="-342900" algn="{algn}"><a:spcAft><a:spcPts val="{spc}"/></a:spcAft>'
               '<a:buFont typeface="+mj-lt"/><a:buAutoNum type="arabicPeriod"/></a:pPr>')
    else:
        ppr = f'<a:pPr algn="{algn}"><a:spcAft><a:spcPts val="{spc}"/></a:spcAft><a:buNone/></a:pPr>'
    return "<a:p>" + ppr + "".join(run_xml(r, sz) for r in runs) + "</a:p>"


NS = ('xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
      'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" '
      'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"')


def frag(doc, xml):
    """Parse an XML fragment (with a/p/r prefixes) and import its children into doc."""
    w = minidom.parseString(f"<w {NS}>{xml}</w>").documentElement
    return [doc.importNode(c, True) for c in w.childNodes if c.nodeType == 1]


class Slide:
    def __init__(self, n):
        self.path = os.path.join(UN, "ppt", "slides", f"slide{n}.xml")
        self.doc = minidom.parse(self.path)

    def shape(self, name):
        for tag in ("p:sp", "p:pic", "p:graphicFrame"):
            for sp in self.doc.getElementsByTagName(tag):
                c = sp.getElementsByTagName("p:cNvPr")
                if c and c[0].getAttribute("name") == name:
                    return sp
        raise KeyError(name)

    def text(self, name, paras, sz=None, algn=None, spc=400):
        """paras: list of (runs, bullet) or runs."""
        sp = self.shape(name)
        body = sp.getElementsByTagName("p:txBody")[0]
        ps = body.getElementsByTagName("a:p")
        r0 = ps[0].getElementsByTagName("a:rPr")
        base = sz or (r0[0].getAttribute("sz") if r0 and r0[0].getAttribute("sz") else "1800")
        ppr = ps[0].getElementsByTagName("a:pPr")
        al = algn or (ppr[0].getAttribute("algn") if ppr and ppr[0].getAttribute("algn") else "l")
        for p in list(ps):
            body.removeChild(p)
        xml = ""
        for item in paras:
            runs, bullet = (item if isinstance(item, tuple) else (item, None))
            xml += para_xml(runs, base, al, bullet, spc)
        for node in frag(self.doc, xml):
            body.appendChild(node)

    def replace_exact(self, old, new):
        n = 0
        for t in self.doc.getElementsByTagName("a:t"):
            if t.firstChild is not None and unicodedata.normalize("NFC", t.firstChild.data) == unicodedata.normalize("NFC", old):
                t.firstChild.data = new
                n += 1
        return n

    def resize(self, name, w_in=None, h_in=None, x_in=None, y_in=None):
        sp = self.shape(name)
        off = sp.getElementsByTagName("a:off")[0]
        ext = sp.getElementsByTagName("a:ext")[0]
        if w_in is not None: ext.setAttribute("cx", str(int(w_in * EMU)))
        if h_in is not None: ext.setAttribute("cy", str(int(h_in * EMU)))
        if x_in is not None: off.setAttribute("x", str(int(x_in * EMU)))
        if y_in is not None: off.setAttribute("y", str(int(y_in * EMU)))

    def remove(self, name):
        sp = self.shape(name)
        sp.parentNode.removeChild(sp)

    def append_shape(self, xml):
        tree = self.doc.getElementsByTagName("p:spTree")[0]
        for node in frag(self.doc, xml):
            tree.appendChild(node)

    def table_cell(self, row, col, runs, sz="1600"):
        tbl = self.doc.getElementsByTagName("a:tbl")[0]
        tr = tbl.getElementsByTagName("a:tr")[row]
        tc = tr.getElementsByTagName("a:tc")[col]
        body = tc.getElementsByTagName("a:txBody")[0]
        for p in list(body.getElementsByTagName("a:p")):
            body.removeChild(p)
        for node in frag(self.doc, para_xml(runs, sz, "l", None, 0)):
            body.appendChild(node)

    def save(self):
        with open(self.path, "w", encoding="utf-8") as fh:
            fh.write(self.doc.toxml())


def caption_box(shape_id, name, x, y, w, h, runs, sz="1600"):
    return (f'<p:sp><p:nvSpPr><p:cNvPr id="{shape_id}" name="{name}"/><p:cNvSpPr txBox="1"/><p:nvPr/></p:nvSpPr>'
            f'<p:spPr><a:xfrm><a:off x="{int(x*EMU)}" y="{int(y*EMU)}"/><a:ext cx="{int(w*EMU)}" cy="{int(h*EMU)}"/></a:xfrm>'
            '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom><a:noFill/></p:spPr>'
            '<p:txBody><a:bodyPr wrap="square" lIns="36576" rIns="36576" tIns="36576" bIns="36576"><a:normAutofit/></a:bodyPr><a:lstStyle/>'
            + para_xml(runs, sz) + '</p:txBody></p:sp>')


def card_xml(shape_id, name, x, y, w, h, term, definition, example):
    for r in definition:
        r["sz"] = r["sz"] or "1100"
    body = (para_xml([R(term, b=True, color="16233F", sz="1250")], "1250", spc=150)
            + para_xml(definition, "1100", spc=150)
            + para_xml([R("Ví dụ: ", b=True, color=BLUE, sz="1050"), R(example, i=True, color=MUTED, sz="1050")], "1050", spc=0))
    return (f'<p:sp><p:nvSpPr><p:cNvPr id="{shape_id}" name="{name}"/><p:cNvSpPr/><p:nvPr/></p:nvSpPr>'
            f'<p:spPr><a:xfrm><a:off x="{int(x*EMU)}" y="{int(y*EMU)}"/><a:ext cx="{int(w*EMU)}" cy="{int(h*EMU)}"/></a:xfrm>'
            '<a:prstGeom prst="roundRect"><a:avLst><a:gd name="adj" fmla="val 8000"/></a:avLst></a:prstGeom>'
            '<a:solidFill><a:srgbClr val="F4F7FB"/></a:solidFill><a:ln w="15875"><a:solidFill><a:srgbClr val="5E8FC6"/></a:solidFill></a:ln></p:spPr>'
            '<p:txBody><a:bodyPr wrap="square" lIns="91440" rIns="91440" tIns="54864" bIns="54864" anchor="ctr"><a:normAutofit/></a:bodyPr><a:lstStyle/>'
            + body + '</p:txBody></p:sp>')


def sci(mant, exp, color=INK, b=False):
    """'7,3·10^-15' as runs with a superscript exponent."""
    return [R(f"{mant}·10", b=b, color=color), R(f"−{exp}", b=b, color=color, sup=True)]


# ------------------------------------------------------------------ 1. structure
def structure():
    if os.path.exists(UN):
        shutil.rmtree(UN)
    zipfile.ZipFile(SRC).extractall(UN)
    rels = open(os.path.join(UN, "ppt/_rels/presentation.xml.rels"), encoding="utf-8").read()
    rid2n = {m.group(1): int(m.group(2)) for m in re.finditer(r'Id="(rId\d+)"[^>]*Target="slides/slide(\d+)\.xml"', rels)}
    rid2n.update({m.group(2): int(m.group(1)) for m in re.finditer(r'Target="slides/slide(\d+)\.xml"[^>]*Id="(rId\d+)"', rels)})
    pres_path = os.path.join(UN, "ppt/presentation.xml")
    doc = minidom.parse(pres_path)
    lst = doc.getElementsByTagName("p:sldIdLst")[0]
    ids = {rid2n[s.getAttribute("r:id")]: s for s in lst.getElementsByTagName("p:sldId")}
    for s in list(lst.getElementsByTagName("p:sldId")):
        lst.removeChild(s)
    for n in KEEP:
        lst.appendChild(ids[n])
    open(pres_path, "w", encoding="utf-8").write(doc.toxml())
    subprocess.run(["python3", f"{SKILL}/scripts/clean.py", UN], check=True, capture_output=True)
    # figures (same aspect ratios as the template's example figures)
    shutil.copy(os.path.join(HERE, "figs/fig_method.png"), os.path.join(UN, "ppt/media/image8.png"))
    shutil.copy(os.path.join(HERE, "figs/fig_results.png"), os.path.join(UN, "ppt/media/image9.png"))
    shutil.copy(os.path.join(HERE, "figs/qr_paper.png"), os.path.join(UN, "ppt/media/image11.png"))


# ------------------------------------------------------------------ 2. content
FOOT_L = "NT547 · Nhóm 10"
FOOT_C = "Nhóm 10 · Sridhar et al., USENIX Security 2026"


def footer(s, page):
    s.replace_exact("‹Tên viết tắt›", FOOT_L)
    # the centre footer is split into several runs: rewrite the whole shape
    for sp in s.doc.getElementsByTagName("p:sp"):
        txt = "".join(t.firstChild.data for t in sp.getElementsByTagName("a:t") if t.firstChild)
        norm = unicodedata.normalize("NFC", txt).replace(" ", "")
        if norm == unicodedata.normalize("NFC", "‹Họtên›·‹Tênngắnbàibáo›"):
            name = sp.getElementsByTagName("p:cNvPr")[0].getAttribute("name")
            s.text(name, [[R(FOOT_C, color=s_color(s, name))]], spc=0)
    for old in [f"{k}/11" for k in range(1, 12)]:
        s.replace_exact(old, page)


def content():
    # ---- 1 title
    s = Slide(1)
    s.text("TextBox 5", [[R("Nhóm 10  |  Báo cáo tiến độ NT547", color=s_color(s, "TextBox 5"))]])
    s.text("TextBox 6", [[R("Xấp xỉ hàm phi đa thức trong mạch ZK cho DeFi: tái lập và mở rộng", b=True,
                            color=s_color(s, "TextBox 6"))]])
    s.text("TextBox 7", [[R("Bài báo tái lập: Sridhar và cộng sự · USENIX Security 2026 (CORE A*)",
                            color=s_color(s, "TextBox 7"))]])
    c9 = s_color(s, "TextBox 9")
    s.text("TextBox 9", [[R("Duong Phuoc Thinh (23521497) · Cao Trinh Thinh (23521493)", b=True, color=c9),
                          R("   |   GVHD: Tran Tuan Dung", color=c9)],
                         [R("TP. Hồ Chí Minh, 12/2026   |   Trường Đại học Công nghệ Thông tin, ĐHQG-HCM", color=c9)]])
    c11 = s_color(s, "TextBox 11")
    s.text("TextBox 11", [[R("NHÓM", b=True, color=c11)], [R("10", b=True, color=c11, sz="2000")]], spc=0)
    s.save()

    # ---- 3 paper in one slide
    s = Slide(2)
    s.text("TextBox 8", [
        [R("Efficiently Provable Approximations for Non-Polynomial Functions", b=True)],
        [R("Sriram Sridhar, Shravan Srinivasan, Dimitrios Papadopoulos, Charalampos Papamanthou", sz="1500")],
        [R("USENIX Security Symposium, 2026 (hạng CORE A*)", sz="1600")],
        [R("usenix.org/conference/usenixsecurity26/presentation/sridhar", color=BLUE, sz="1400")]], spc=500)
    s.remove("TextBox 10")
    s.remove("Rectangle 9")
    s.append_shape(
        '<p:pic><p:nvPicPr><p:cNvPr id="40" name="QR code" descr="Mã QR dẫn tới trang bài báo trên USENIX"/>'
        '<p:cNvPicPr><a:picLocks noChangeAspect="1"/></p:cNvPicPr><p:nvPr/></p:nvPicPr>'
        '<p:blipFill><a:blip r:embed="rIdQR"/><a:stretch><a:fillRect/></a:stretch></p:blipFill>'
        f'<p:spPr><a:xfrm><a:off x="{int(10.41*EMU)}" y="{int(1.50*EMU)}"/><a:ext cx="{int(1.80*EMU)}" cy="{int(1.80*EMU)}"/></a:xfrm>'
        '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom></p:spPr></p:pic>')
    s.text("TextBox 14", [[R("Bài báo chứng minh các hàm phi đa thức trong ZKP bằng "),
                           R("cầu phương Gauss–Legendre", b=True), R(" và "), R("xấp xỉ Padé", b=True),
                           R(", với độ sâu nhân không đổi (≤ 4) và sai số tuyệt đối thấp hơn 2–256 lần so với baseline — nhưng chỉ thử trên "),
                           R("một hệ chứng minh (Noir)", b=True), R(".")]], sz="1600")
    footer(s, "1/8"); s.save()
    rels = os.path.join(UN, "ppt/slides/_rels/slide2.xml.rels")
    x = open(rels, encoding="utf-8").read()
    x = x.replace("</Relationships>", '<Relationship Id="rIdQR" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" Target="../media/image11.png"/></Relationships>')
    open(rels, "w", encoding="utf-8").write(x)

    # ---- 3 problem (template slide 5)
    s = Slide(5)
    s.replace_exact("Vấn đề mà bài báo giải quyết", "Vấn đề: DeFi cần hàm phi đa thức")
    s.text("TextBox 9", [[R("Vấn đề:", b=True), R(" mạch ZK chỉ có phép cộng và phép nhân — vậy làm sao chứng minh một giao dịch DeFi cần "),
                          R("e"), R("x", sup=True), R(", ln x và √x?")]])
    s.text("TextBox 13", [
        [R("Một lệnh swap trên Balancer tính "), R("A", b=True), R("out", sup=True, b=True),
         R(" = B"), R("out", sup=True), R("·(1 − (B"), R("in", sup=True), R("/(B"), R("in", sup=True), R("+A"), R("in", sup=True), R("))"), R("w", sup=True), R(")"),
         R("; lũy thừa w cần e"), R("x", sup=True), R(" và ln x.")],
        [R("Uniswap cần √(1,0001"), R("t", sup=True), R("); quyền chọn cần ln, √ và Φ.")],
        [R("Tiền thật đi theo kết quả, nên sai số và hướng làm tròn rất quan trọng.", b=True)]], sz="1600")
    s.text("TextBox 17", [
        ([R("Bảng tra:", b=True), R(" rẻ nhưng sai số lớn (sigmoid 256 ô: "), *sci("1,6", 2), R(").")], "dot"),
        ([R("Đa thức toàn cục:", b=True), R(" không đạt độ chính xác 2"), R("−20", sup=True), R(" trên miền rộng.")], "dot"),
        ([R("Bài báo gốc:", b=True), R(" chỉ thử một hệ chứng minh, không xét tràn trường số, triệt tiêu và hướng làm tròn của DeFi.")], "dot")],
        sz="1600")
    footer(s, "2/8"); s.save()

    # ---- 4 RQ & contributions (template slide 6)
    s = Slide(6)
    s.text("TextBox 10", [
        ([R("RQ1:", b=True), R(" kết quả của bài báo có tái lập được không?")], "num"),
        ([R("RQ2:", b=True), R(" các phương pháp so sánh ra sao trên hai hệ chứng minh (Groth16, UltraHonk)?")], "num"),
        ([R("RQ3:", b=True), R(" chọn phương pháp theo hệ và sửa công thức DeFi có cải thiện được không?")], "num")], sz="1600")
    s.replace_exact("Đóng góp theo tác giả", "Đóng góp của nhóm")
    s.text("TextBox 14", [
        ([R("Tái lập:", b=True), R(" chạy mã nguồn của tác giả và tự xây lại phương pháp.")], "num"),
        ([R("Đo:", b=True), R(" 6 thực nghiệm, 34 mạch kiểm tra chéo trên 2 hệ.")], "num"),
        ([R("Cải tiến:", b=True), R(" chọn cấu hình theo hệ; sửa công thức Balancer, Uniswap.")], "num")], sz="1600")
    s.text("TextBox 15", [[R("Thang đánh giá của môn học: ", color=MUTED), R("Đọc → Tái lập → Đo → Cải tiến", b=True, color=INK),
                           R(" — cả bốn bước đã hoàn thành.", color=MUTED)]])
    footer(s, "3/8"); s.save()

    # ---- 5 method (template slide 8)
    s = Slide(8)
    s.text("TextBox 8", [[R("Cách đọc hình: ", b=True), R("mỗi phương pháp được mô tả một lần, sinh ra mạch cho hai hệ chứng minh và một bản tham chiếu Python; thẻ cam là phần cải tiến của nhóm.")]])
    s.text("TextBox 12", [[R("Cùng một mô tả sinh ra mọi mạch, nên so sánh giữa hai hệ là công bằng và kiểm tra được tự động: "),
                           R("34/34 mạch cho kết quả giống hệt tham chiếu.", b=True)]], sz="1700")
    footer(s, "4/8"); s.save()

    # ---- 6 setup (template slide 10)
    s = Slide(10)
    s.table_cell(0, 1, [R("Trong dự án", b=True, color="FFFFFF")])
    rows = [("Bài báo tái lập", [R("Sridhar et al. (USENIX Security 2026): mã nguồn trên Zenodo và bản tự xây lại")]),
            ("Hàm và miền", [R("e"), R("x", sup=True), R(", ln x, √x, sigmoid ở 32 bit; e"), R("−x", sup=True), R(", sigmoid trên [−1, 1] như bài báo")]),
            ("Hệ chứng minh", [R("Circom + Groth16 (R1CS); Noir + Barretenberg (UltraHonk)")]),
            ("Thước đo", [R("sai số (bit), số ràng buộc và số cổng, thời gian chứng minh (trung vị 5 lần)")]),
            ("Ứng dụng DeFi", [R("Balancer, Uniswap v3, Black–Scholes")])]
    for i, (k, v) in enumerate(rows, start=1):
        s.table_cell(i, 0, [R(k, b=True)])
        s.table_cell(i, 1, v)
    s.replace_exact("Kiểm tra nhanh", "Lưu ý")
    s.text("TextBox 11", [[R("Một máy tính xách tay (Intel i7-1360P); mạch nhỏ nên thời gian bị chi phí cố định chi phối — vì vậy nhóm so sánh chủ yếu bằng "),
                           R("số ràng buộc và số cổng", b=True), R(".")]], sz="1600")
    footer(s, "5/8"); s.save()

    # ---- 7 reproduction results (template slide 11)
    s = Slide(11)
    s.replace_exact("Kết quả chính", "Kết quả tái lập")
    s.text("TextBox 11", [[R("Với mã nguồn của tác giả, thời gian chứng minh trên máy của nhóm "), R("nhanh hơn 6–32%", b=True),
                           R(" so với số trong bài báo; thứ tự các phương pháp ở 16 bit giữ nguyên.")]], sz="1600")
    s.replace_exact("Con số này nói gì?", "Còn độ chính xác?")
    s.text("TextBox 15", [[R("Sai số ≈ 4 bit của Gauss–Legendre "), R("chỉ đúng khi số nút tăng theo độ chính xác", b=True),
                           R(" (3,5 bit với 8 nút, 32 bit). Script đo sai số của bài báo không được công bố.")]], sz="1600")
    footer(s, "6/8"); s.save()

    # ---- 8 improvements (template slide 13)
    s = Slide(13)
    s.replace_exact("Điểm mạnh và điểm yếu", "Cải tiến của nhóm")
    s.replace_exact("Điểm mạnh", "Cải tiến 1")
    s.replace_exact("Điểm yếu", "Cải tiến 2")
    s.resize("Rounded Rectangle 12", w_in=1.53); s.resize("TextBox 13", w_in=1.53)
    s.text("TextBox 10", [
        ([R("Chọn phương pháp theo hệ chứng minh", b=True)], None),
        ([R("Groth16: ít hơn "), R("1,8–2,9 lần", b=True, color=BLUE), R(" ràng buộc so với Padé, Gauss–Legendre")], "dot"),
        ([R("UltraHonk: ít hơn "), R("tới 31%", b=True, color=BLUE), R(" cổng so với Padé (3/4 trường hợp)")], "dot")], sz="1500")
    s.text("TextBox 14", [
        ([R("Sửa công thức DeFi", b=True)], None),
        ([R("Balancer: sai số "), *sci("7,3", 15), R(" → "), *sci("2,2", 18, color=BLUE, b=True), R("; 0 lần trả dư / 2000 giao dịch")], "dot"),
        ([R("Uniswap: phép toán on-chain tràn trường số → thiết kế lại")], "dot")], sz="1500")
    s.replace_exact("Mức tin cậy của kết luận", "Kết luận chung")
    s.text("TextBox 18", [[R("Cấu hình tốt nhất khác nhau giữa hai hệ ở "), R("10/12 trường hợp", b=True),
                           R(": phải chọn phương pháp theo hệ chứng minh, và sửa công thức trước khi xấp xỉ.")]], sz="1700")
    footer(s, "7/8"); s.save()

    # ---- 9 summary (template slide 15)
    s = Slide(15)
    s.replace_exact("3 điều cần nhớ về bài báo", "3 điều cần nhớ")
    s.text("TextBox 10", [
        ([R("Đã tái lập:", b=True), R(" tốc độ của bài báo đúng trên máy của nhóm (nhanh hơn 6–32%); độ chính xác chỉ đúng một phần.")], "num"),
        ([R("Phương pháp tốt nhất phụ thuộc hệ chứng minh:", b=True), R(" chọn sai có thể tốn gấp đôi.")], "num"),
        ([R("Trong DeFi, sửa công thức quan trọng hơn phép xấp xỉ:", b=True), R(" Balancer chính xác hơn, không trả dư.")], "num")],
        sz="1800", spc=900)
    s.append_shape(caption_box(41, "Status caption", 0.67, 4.85, 11.99, 0.9,
                               [R("Tiếp theo: ", b=True), R("hoàn thiện báo cáo và luyện tập. "),
                                R("Hạn chế: ", b=True), R("một máy tính, mạch nhỏ; cận sai số được đo, chưa được chứng minh.", color=MUTED)]))
    footer(s, "8/8"); s.save()

    # ---- 10 closing (template slide 16)
    s = Slide(16)
    c = s_color(s, "TextBox 4")
    s.text("TextBox 4", [[R("Duong Phuoc Thinh · 23521497@gm.uit.edu.vn   |   Cao Trinh Thinh · 23521493@gm.uit.edu.vn", color=c)],
                         [R("Nhóm 10 · NT547 · GVHD: Tran Tuan Dung", color=c)]])
    s.save()


def s_color(slide, name):
    sp = slide.shape(name)
    c = sp.getElementsByTagName("a:srgbClr")
    for node in c:
        p = node.parentNode.parentNode
        if p.tagName == "a:rPr" and node.getAttribute("val") != ORANGE:
            return node.getAttribute("val")
    return INK


def pack():
    if os.path.exists(OUT):
        os.remove(OUT)
    subprocess.run(["zip", "-XrDyq", OUT, "."], cwd=UN, check=True)


if __name__ == "__main__":
    structure(); content(); pack()
    print("wrote", OUT)
