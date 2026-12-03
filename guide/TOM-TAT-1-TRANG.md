# Dự án trong 1 trang (đọc trong 5 phút)

## 1. Vấn đề — 1 câu
DeFi (sàn giao dịch, quyền chọn…) cần tính **eˣ, ln, √**, nhưng **mạch ZK chỉ có phép cộng và phép nhân**
→ phải **xấp xỉ**: càng chính xác thì chứng minh càng tốn.

## 2. Bài báo nhóm chọn
**Sridhar et al., USENIX Security 2026 (CORE A\*)** — dùng **Gauss–Legendre** (kiểm tra đáp án bằng tích phân)
và **Padé** (phân số của hai đa thức). Điểm yếu: **chỉ thử trên một hệ chứng minh (Noir)**.

## 3. Nhóm đã làm gì — 4 bước của môn học
| Bước | Nhóm làm | Kết quả chính |
|---|---|---|
| **Đọc** | Đọc kỹ bài báo | Hiểu 2 ý tưởng: Gauss–Legendre, Padé |
| **Tái lập** | Chạy **mã của tác giả** + **tự xây lại** | Tốc độ: **đúng** (máy nhóm nhanh hơn 6–32%). Độ chính xác: **đúng một phần** |
| **Đo** | 6 thực nghiệm, **2 hệ chứng minh** (Groth16, UltraHonk) | 34/34 mạch cho kết quả giống hệt bản tham chiếu |
| **Cải tiến** | Chọn phương pháp theo hệ; sửa công thức DeFi | Xem mục 4 |

## 4. Hai cải tiến — phải nhớ
1. **Chọn phương pháp theo hệ chứng minh.** Cấu hình tốt nhất khác nhau ở **10/12** trường hợp.
   Trên Groth16 nhóm cần **ít hơn 1,8–2,9 lần** ràng buộc so với Padé/Gauss–Legendre; chọn sai có thể **tốn gấp đôi**.
2. **Sửa công thức DeFi, không chỉ phép xấp xỉ.** Balancer: sai số **7,3·10⁻¹⁵ → 2,2·10⁻¹⁸**,
   làm tròn an toàn **không trả dư lần nào** (2000 giao dịch). Uniswap: phép toán on-chain **tràn trường số** → thiết kế lại.

## 5. Ba câu để nói khi bị hỏi
- *"Chúng em tái lập được tốc độ của bài báo; độ chính xác chỉ đúng một phần vì script đo sai số không được công bố."*
- *"Phương pháp tốt nhất phụ thuộc vào hệ chứng minh — đó là cải tiến chính của nhóm."*
- *"Trong DeFi, lỗi lớn nhất nằm ở công thức (mất chữ số, hướng làm tròn, tràn số), không chỉ ở phép xấp xỉ."*

## 6. Hạn chế (nói thẳng nếu bị hỏi)
Một máy tính, mạch nhỏ; cận sai số **được đo**, chưa **được chứng minh**.

---
Muốn hiểu sâu hơn: `guide/study-guide-vi.pdf` (mục 3, 4, 7) · Slide: `slides/NT547_Nhom10_BaoCaoTienDo.pptx`
