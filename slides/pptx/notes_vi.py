"""Vietnamese speaker notes for slides/NT547_Nhom10_BaoCaoTienDo.pptx — single source.

Each entry: title, time (seconds), on_slide (what the slide shows), say (spoken script, concept-first),
numbers (figures to stress; all from notes/findings.md), transition.
Used by add_notes.py (PPTX notes) and export_notes.py (Markdown + PDF script).
"""

SLIDES = [
    dict(
        title="Trang bìa", time=20,
        on_slide="Tên đề tài, Nhóm 10, bài báo được tái lập, thành viên và GVHD.",
        say=("Em chào thầy và các bạn. Nhóm 10 gồm Duong Phuoc Thinh và Cao Trinh Thinh, giảng viên hướng dẫn là thầy Tran Tuan Dung. "
             "Đề tài của nhóm là xấp xỉ hàm phi đa thức trong mạch ZK cho DeFi. Nhóm đọc một bài báo ở USENIX Security 2026, "
             "tái lập kết quả của họ, đo đạc trên hai hệ chứng minh, và đề xuất cải tiến."),
        numbers=[],
        transition="Trước hết, đây là bài báo mà nhóm chọn.",
    ),
    dict(
        title="Bài báo trong một slide", time=60,
        on_slide="Tên bài báo, tác giả, USENIX Security 2026 (hạng CORE A*), mã QR tới trang bài báo, một câu tóm tắt.",
        say=("Bài báo của Sridhar và cộng sự, đăng ở USENIX Security 2026, một hội nghị hạng A* theo bảng xếp hạng CORE. "
             "Bài toán của họ: chứng minh bằng ZKP các hàm phi đa thức như e mũ x, sigmoid, erf, với chi phí thấp và sai số nhỏ. "
             "Họ dùng hai kỹ thuật. Thứ nhất, cầu phương Gauss–Legendre: người chứng minh đưa sẵn đáp án, mạch kiểm tra đáp án đó "
             "bằng một tích phân, được xấp xỉ bằng tổng có trọng số tại n điểm; nhờ vậy độ sâu phép nhân của mạch không đổi. "
             "Thứ hai, xấp xỉ Padé: thay hàm bằng tỉ số của hai đa thức P chia Q, phép chia được kiểm tra trong mạch. "
             "Điểm cần chú ý: họ chỉ đánh giá trên một hệ chứng minh là Noir."),
        numbers=["CORE A*", "sai số tuyệt đối thấp hơn baseline 2–256 lần (miền từ 64 bit)", "chỉ một hệ chứng minh (Noir)"],
        transition="Vậy vì sao DeFi lại cần những hàm này?",
    ),
    dict(
        title="Vấn đề: DeFi cần hàm phi đa thức", time=60,
        on_slide="Câu hỏi vấn đề; bối cảnh Balancer, Uniswap, quyền chọn; ba lý do các cách cũ chưa đủ.",
        say=("Một mạch ZK biểu diễn phép tính chỉ bằng phép cộng và phép nhân trên số nguyên modulo một số nguyên tố p, gọi là trường hữu hạn. "
             "Trong mạch không có sẵn phép chia, căn hay hàm mũ. Nhưng công thức DeFi lại cần chúng: lệnh swap của Balancer có lũy thừa w, "
             "mà x mũ w chính là e mũ w nhân ln x; Uniswap cần căn của 1,0001 mũ t; quyền chọn cần ln, căn và hàm phân phối chuẩn Phi. "
             "Vì tiền thật đi theo kết quả, sai số và hướng làm tròn đều quan trọng. "
             "Các cách cũ chưa đủ: bảng tra thì rẻ nhưng sai số lớn; đa thức toàn cục không đạt độ chính xác 2 mũ trừ 20 trên miền rộng; "
             "còn bài báo gốc không xét các lỗi riêng của DeFi như tràn trường số, triệt tiêu chữ số và hướng làm tròn."),
        numbers=["bảng tra sigmoid 256 ô: sai số 1,6·10⁻²", "mục tiêu 2⁻²⁰ ≈ một phần triệu"],
        transition="Từ đó, nhóm đặt ra ba câu hỏi nghiên cứu.",
    ),
    dict(
        title="Câu hỏi nghiên cứu và đóng góp", time=50,
        on_slide="RQ1–RQ3 bên trái; ba đóng góp của nhóm bên phải; dòng thang đánh giá của môn học.",
        say=("Nhóm đặt ba câu hỏi, dựa trên đề tài được giao và yêu cầu của môn. RQ1: kết quả của bài báo có tái lập được không. "
             "RQ2: các phương pháp so sánh ra sao trên hai hệ chứng minh là Groth16 và UltraHonk. "
             "RQ3: chọn phương pháp theo từng hệ và sửa công thức DeFi có cải thiện được không. "
             "Tương ứng, nhóm có ba đóng góp: tái lập bằng mã của tác giả và bằng bản tự cài đặt; đo bằng sáu thực nghiệm trên hai hệ; "
             "và hai cải tiến. Như vậy cả bốn bước của môn học là đọc, tái lập, đo và cải tiến đều đã hoàn thành."),
        numbers=["6 thực nghiệm", "34 mạch kiểm tra chéo", "2 hệ chứng minh"],
        transition="Để trả lời các câu hỏi này, nhóm xây dựng quy trình sau.",
    ),
    dict(
        title="Tổng quan phương pháp", time=60,
        on_slide="Sơ đồ: hàm cần tính → mô tả + bộ tối ưu (thẻ cam) → tham chiếu Python, Circom→Groth16, Noir→UltraHonk → kiểm tra chéo và đo.",
        say=("Mỗi phương pháp xấp xỉ được viết một lần dưới dạng một mô tả trung gian, gồm các phép toán nguyên: cộng, nhân, cắt bớt sau phép nhân, "
             "kiểm tra phạm vi, tra bảng và gợi ý. Bộ tối ưu, là thẻ màu cam, chọn hai tham số: s là số bit chọn khúc, tức miền được chia thành "
             "2 mũ s khúc, và d là bậc đa thức trên mỗi khúc; nó chọn cặp s, d rẻ nhất mà vẫn đạt sai số mục tiêu, riêng cho từng hệ. "
             "Từ một mô tả, công cụ sinh tự động ba phiên bản: một bản tham chiếu Python thực hiện đúng các phép toán nguyên đó, "
             "một mạch Circom chứng minh bằng Groth16 với ràng buộc dạng a nhân b bằng c, và một mạch Noir chứng minh bằng UltraHonk. "
             "Cả ba được chạy trên cùng đầu vào và phải cho kết quả giống hệt nhau; khi cố ý sửa sai một giá trị gợi ý thì mạch từ chối."),
        numbers=["34/34 mạch cho kết quả giống hệt tham chiếu"],
        transition="Cụ thể, nhóm đo những gì?",
    ),
    dict(
        title="Thiết lập thực nghiệm", time=50,
        on_slide="Bảng: bài báo tái lập, hàm và miền, hệ chứng minh, thước đo, ứng dụng DeFi; ô Lưu ý.",
        say=("Nhóm tái lập bằng hai cách: chạy mã nguồn của tác giả trên Zenodo, và tự cài đặt lại phương pháp. "
             "Các hàm được đo là e mũ x, ln x, căn và sigmoid ở độ chính xác 32 bit, cộng với e mũ trừ x và sigmoid trên đoạn trừ 1 đến 1 như bài báo. "
             "Thước đo gồm sai số tính bằng bit, số ràng buộc của Groth16, số cổng của UltraHonk, và thời gian chứng minh lấy trung vị năm lần chạy. "
             "Lưu ý: mọi thứ chạy trên một laptop, và mạch nhỏ nên thời gian chủ yếu là chi phí cố định; mọi phương pháp đều mất khoảng 0,3 giây với Groth16. "
             "Vì vậy nhóm so sánh chủ yếu bằng số ràng buộc và số cổng, là những đại lượng không phụ thuộc máy."),
        numbers=["Groth16: 0,32–0,38 s cho mọi phương pháp", "UltraHonk: 0,08–0,10 s"],
        transition="Bây giờ là kết quả tái lập.",
    ),
    dict(
        title="Kết quả tái lập", time=70,
        on_slide="Biểu đồ cột: thời gian chứng minh của bài báo (xám) và của nhóm đo bằng mã tác giả (xanh), sigmoid, 16 và 32 bit.",
        say=("Cột xám là số của bài báo, cột xanh là số nhóm đo lại bằng chính mã của tác giả. Trên máy của nhóm, thời gian nhanh hơn từ 6 đến 32 phần trăm, "
             "và thứ tự các phương pháp ở 16 bit giữ nguyên; vậy kết quả về tốc độ được tái lập. Riêng việc bảng tra chậm hơn ở 32 bit thì không tái lập được. "
             "Về độ chính xác: sai số khoảng 4 bit của Gauss–Legendre chỉ đúng khi số nút tăng theo độ chính xác. Với 8 nút ở 32 bit nhóm đo được 3,5 bit, "
             "nhưng với 4 nút ở 32 bit sai số lên tới 19,3 bit. Đây là sai số bảo đảm, tức trường hợp xấu nhất mà mạch vẫn chấp nhận; "
             "nếu người chứng minh trung thực thì sai số là 0 bit. Ngoài ra, bài báo không công bố chương trình tính sai số, nên phần này chỉ kiểm chứng được một phần."),
        numbers=["nhanh hơn 6–32%", "3,5 bit (8 nút, 32 bit)", "19,3 bit (4 nút, 32 bit)"],
        transition="Từ những gì đo được, nhóm đề xuất hai cải tiến.",
    ),
    dict(
        title="Cải tiến của nhóm", time=75,
        on_slide="Cải tiến 1: chọn phương pháp theo hệ chứng minh. Cải tiến 2: sửa công thức DeFi. Ô kết luận chung.",
        say=("Cải tiến thứ nhất là chọn phương pháp theo hệ chứng minh. Ở cùng độ chính xác 2 mũ trừ 20, trên Groth16 phương pháp lai của nhóm cần ít hơn "
             "1,8 đến 2,9 lần ràng buộc so với Padé và Gauss–Legendre. Trên UltraHonk, chính hệ mà bài báo dùng, nhóm cần ít hơn tới 31 phần trăm cổng so với Padé "
             "trong ba trên bốn trường hợp, trường hợp còn lại nhiều hơn 2,6 phần trăm, và ít hơn 1,8 đến 3,2 lần so với Gauss–Legendre. "
             "Lý do: trong R1CS mỗi bit kiểm tra phạm vi tốn một ràng buộc, còn trong UltraHonk kiểm tra phạm vi rẻ nhờ tra bảng nhưng bảng hệ số lại tốn cổng. "
             "Cải tiến thứ hai là sửa công thức DeFi. Công thức Balancer có biểu thức 1 trừ b mũ w; khi giao dịch nhỏ, b rất gần 1, phép trừ hai số gần bằng nhau "
             "làm mất chữ số có nghĩa. Nhóm viết lại thành v nhân H của v để tránh phép trừ đó: sai số giảm từ 7,3 nhân 10 mũ trừ 15 của mã on-chain xuống "
             "2,2 nhân 10 mũ trừ 18; thêm làm tròn an toàn thì không trả dư lần nào trong 2000 giao dịch. Với Uniswap, mã on-chain nhân các số 128 bit nên tích lên tới "
             "2 mũ 256, vượt trường số khoảng 2 mũ 254, nên nhóm thiết kế lại mạch. Kết luận chung: cấu hình tốt nhất khác nhau giữa hai hệ ở 10 trên 12 trường hợp."),
        numbers=["Groth16: ít hơn 1,8–2,9 lần ràng buộc", "UltraHonk: ít hơn tới 31% cổng so với Padé (3/4 trường hợp)",
                 "Balancer: 7,3·10⁻¹⁵ → 2,2·10⁻¹⁸", "0 lần trả dư / 2000 giao dịch", "10/12 trường hợp"],
        transition="Tóm lại, có ba điều cần nhớ.",
    ),
    dict(
        title="Tóm tắt", time=50,
        on_slide="Ba điều cần nhớ; dòng tiếp theo và hạn chế.",
        say=("Thứ nhất, nhóm đã tái lập bài báo: kết quả tốc độ đúng trên máy của nhóm, còn kết quả độ chính xác chỉ đúng một phần. "
             "Thứ hai, phương pháp tốt nhất phụ thuộc vào hệ chứng minh; chọn sai có thể tốn gấp đôi. "
             "Thứ ba, trong DeFi, sửa công thức quan trọng không kém phép xấp xỉ. "
             "Bước tiếp theo là hoàn thiện báo cáo. Hạn chế: thí nghiệm chạy trên một laptop với mạch nhỏ, và cận sai số được đo trên tập điểm chứ chưa được chứng minh bằng toán."),
        numbers=["chọn sai cấu hình: tốn tới gấp đôi (+101%)"],
        transition="",
    ),
    dict(
        title="Xin cảm ơn", time=10,
        on_slide="Lời cảm ơn, thông tin liên hệ.",
        say="Cảm ơn thầy và các bạn đã lắng nghe. Nhóm em sẵn sàng trả lời câu hỏi.",
        numbers=[], transition="",
    ),
]
