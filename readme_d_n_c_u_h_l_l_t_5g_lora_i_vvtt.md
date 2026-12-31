# Hệ thống Cứu hộ Lũ lụt Khẩn cấp dựa trên Kiến trúc Mạng lai ghép 5G – LoRa, 5G MEC và UAV (RescuePod)

**Cuộc thi:** Thách thức Đổi mới Sáng tạo Ứng dụng Công nghệ Vô tuyến (WIC-2026) – Vòng 1 (Sơ loại)

**Chủ đề:** Đổi mới sáng tạo trong ứng dụng công nghệ 5G

**Đội thi:** VVTT – Trường Đại học Giao thông Vận tải TP. Hồ Chí Minh (UTH)

**Đơn vị:** Khoa Kỹ thuật Điện tử Viễn thông và Khoa Công nghệ Kỹ thuật Ô tô

## 1. Tuyên bố minh bạch dữ liệu

Toàn bộ số liệu định lượng trong kho lưu trữ này là **dữ liệu mô phỏng / tổng hợp kỹ thuật (Synthetic Model Outputs)** được xuất trực tiếp từ mã nguồn `demo_simulation_5g_lora_VVTT.py` (cố định hạt giống `SEED = 42`) dựa trên các mô hình toán – vật lý công khai (`ITU-R P.525`, công thức Time-on-Air chuẩn Semtech SX126x/AN1200.22, Pure ALOHA/ADR, mô hình dung lượng tham số 4G/5G và lưới 12 cụm nạn nhân giả lập).

**Không phải số liệu đo đạc thực địa từ nhà mạng viễn thông hay hiện trường bão lũ.**

## 2. Cấu trúc thư mục minh chứng

| Tệp tin | Mô tả | 
| ----- | ----- | 
| `demo_simulation_5g_lora_VVTT.py` | Mã nguồn mô phỏng klink mã nguồn nhan cài thư viện ngoài). | 
| `simulation_results_VVTT.json` | Tệp JSON chứa toàn bộ đầu ra kiểm toán từ mô phỏng (`SEED = 42`). | 
| `simulation_metrics_VVTT.csv` | Bảng tổng hợp các chỉ số chính (mở trực tiếp bằng Excel / Google Sheets). | 
| `dashboard_demo_5g_lora_VVTT.html` | Giao diện Dashboard mô phỏng tương tác chạy **100% ngoại tuyến** trên trình duyệt (Bản đồ GIS 12 cụm mẫu, nút bấm RescuePod, máy tính Link Budget, va chạm ALOHA/ADR, 5G vs 4G và ngân sách pin). | 
| `README.md` | Tài liệu hướng dẫn sử dụng và kiểm toán minh chứng. | 

## 3. Hướng dẫn chạy nhanh (Quick Start)

### A. Chạy lại mô phỏng Python (tái lập 100% kết quả)

Yêu cầu: Python 3.8+ (không cần cài đặt thêm bất kỳ thư viện bên thứ ba nào).

```
python demo_simulation_5g_lora_VVTT.py

```

Sau khi chạy, chương trình sẽ in tóm tắt các bảng chỉ số ra màn hình dòng lệnh và xuất/cập nhật hai tệp `simulation_results_VVTT.json` và `simulation_metrics_VVTT.csv`.

### B. Mở Dashboard mô phỏng tương tác

Nhấp đúp trực tiếp vào tệp `dashboard_demo_5g_lora_VVTT.html` bằng trình duyệt bất kỳ (Chrome, Edge, Firefox, Safari) — không cần kết nối Internet.

* **Tab 1 – Bản đồ GIS & RescuePod:** Chạy hoạt ảnh 2 xuồng cứu hộ, so sánh ưu tiên 5G–LoRa với trung bình 1.000 mẫu FIFO, bấm thử 4 nút vật lý (`SOS Đỏ`, `Nước/Lương thực`, `+1 người`, `Gửi ACK 2 chiều`) để xem khung gói 25 byte và tuyến xuồng tự tính lại.

* **Tab 2 – Máy tính LoRa PHY & Quỹ đường truyền:** Điều chỉnh trực tiếp $P_{tx}$, $L_{extra}$, biên fading, payload và hệ số suy hao $n$.

* **Tab 3 – Va chạm Gói & 5G vs 4G:** Xem biểu đồ PDR (`N = 10..500`), mô hình tham số đường lên 5G/4G theo tải tế bào (`20%–92%`) và phân tích sai lệch điểm rơi theo gió (`2–8 m/s`).

* **Tab 4 – Ngân sách Pin & Kiểm toán Trung thực:** Tính thời lượng pin RescuePod và đối chiếu các giới hạn vật lý/pháp lý.

## 4. Tóm tắt kết quả mô phỏng chính (`SEED = 42`)

* **Tầm phủ tin cậy LoRa 922 MHz** ($P_{tx} = 14\text{ dBm}$, $L_{extra} = 14\text{ dB}$, biên fading $= 12\text{ dB}$):

  * Gateway mặt đất 5 m ($n = 3.3$): **1.78 – 4.26 km** (SF7–SF12).

  * Relay UAV 100 m ($n = 2.6$): **3.87 – 11.72 km** (SF7–SF12).

* **Va chạm gói đa nút (**$T_{rep} = 60\text{ s}$**, 25 byte,** $N = 200$ **nút):** Pure ALOHA 1 kênh SF9 đạt **24.90%**; cấu hình đề xuất 3 kênh + ADR đạt **92.93%** (riêng SOS Cấp 1 lặp 1 lần khác kênh đạt **99.24%**).

* **Tuổi thọ pin RescuePod** (1 cell 18650 2.000 mAh, 75% hữu dụng = 1.500 mAh, dòng ngủ 250 µA): Không tối ưu đạt **0.73 ngày**; SOS Cấp 1 đạt **13.38 ngày**; Ngủ sâu Tiêu chuẩn đạt **39.48 ngày**.

* **Điều phối cứu hộ (12 cụm mẫu, 2 xuồng 4.2 m/s, chưa tính dòng chảy xiết/tải trọng):** Rút thời gian trung bình tiếp cận ca Cấp 1 từ **43.5 phút** (trung bình 1.000 hoán vị FIFO ngẫu nhiên) xuống **17.5 phút (−59.8%)**, giảm tổng quãng đường từ **23.23 km** xuống **14.97 km (−35.6%)**.

## 5. Thành viên đội VVTT & Cố vấn

* **Đội trưởng:** Mai Nguyễn Bảo Thắng (MSSV: `054207006025`) – Điều hành đội, AI trên 5G MEC, MQTT/TLS & GIS.

* **Thành viên:** Nguyễn Thuận (MSSV: `075207008872`) – Kiến trúc 5G–LoRa, mô phỏng Python & Dashboard HTML.

* **Thành viên:** Trần Long Vỹ (MSSV: `064207011387`) – Phần cứng RescuePod, nguồn ngủ sâu & vỏ IP67/EVA.

* **Thành viên:** Lê Thị Kiều Vy (MSSV: `072307004308`) – Đối chiếu quy định, kế hoạch kiểm chứng 30–90 ngày & hồ sơ.

* **Cố vấn học thuật (UTH):** TS. Trần Thanh Vũ; ThS. Dương Thùy Liên.

## 6. Ghi chú sử dụng AI & Tuân thủ pháp lý

Đội sử dụng công cụ AI hỗ trợ phản biện kỹ thuật, kiểm tra lỗi mô hình hóa, rà soát bố cục và lập trình mô phỏng; toàn bộ giả định và kết quả số đã được đội tự kiểm chứng. Khi triển khai thực nghiệm giai đoạn sau, đội cam kết tuân thủ quy định hiện hành của Việt Nam về tần số vô tuyến điện miễn phép (Cục Tần số), hoạt động tàu bay không người lái và bảo vệ dữ liệu cá nhân.