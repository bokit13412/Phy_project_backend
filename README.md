# Cốc Hát Lab – Backend (FastAPI)

## Chạy thử trên máy
    pip install -r requirements.txt
    uvicorn main:app --reload
Mở http://127.0.0.1:8000/docs để bấm thử từng endpoint.

## Đưa lên mạng (Render.com, miễn phí)
1. Tạo repo GitHub, đưa 3 file: main.py, requirements.txt, README.md lên.
2. Render.com > New > Web Service > chọn repo.
3. Build Command:  pip install -r requirements.txt
   Start Command:  uvicorn main:app --host 0.0.0.0 --port $PORT
4. Chờ deploy xong, lấy link dạng https://ten-cua-ban.onrender.com
   (gói miễn phí "ngủ" sau ~15 phút: mở /health trước giờ demo ~1 phút để đánh thức.)

## Hợp đồng dữ liệu (API contract)
Base URL: https://ten-cua-ban.onrender.com   (mọi endpoint dùng POST, JSON)

| Endpoint | Gửi lên | Nhận về chính |
|---|---|---|
| /resonance | f0, q, static_disp | f_res, gain_max, bandwidth_hz, curve[{f, gain, amplitude, phase_deg}] |
| /time_response | f0, q, drive_freq, static_disp, periods, break_amplitude | steady_amplitude, time_to_break_s, broke, trajectory[{t, x}] |
| /glass | f0, k, water_ml, capacity_ml | frequency, note{name, cents}, fill_percent |
| /fit | points[{water_ml, f_hz}] (>=3) | f0, k, r_squared, points[{f_measured, f_model, error_percent}] |
| /song | song, tonic_midi, f0, k, capacity_ml | glasses[{note, water_ml, feasible}], sequence[chỉ số ly] |

## PROMPT DÁN CHO AI FRONTEND (Lovable / Bolt / v0)
---
Tôi đã có Backend API vật lí chạy tại https://TEN-CUA-BAN.onrender.com (CORS đã mở). Hãy tạo web
"Cốc Hát Lab" (giao diện tiếng Việt, responsive, có tab) gọi API bằng fetch POST JSON như sau:

TAB 1 – Cộng hưởng: thanh trượt f0 (200–2000 Hz), Q (1–1000), static_disp (0.1–5).
  Gọi POST /resonance, vẽ đồ thị biên độ (trục y) theo f (trục x), đánh dấu điểm f_res, hiện f_res,
  gain_max, bandwidth_hz. Có nút bật/tắt đường pha (phase_deg).

TAB 2 – Ly rung: thanh trượt drive_freq và nút "Phát". Gọi POST /time_response (periods=80,
  break_amplitude=60). Vẽ miệng ly nhìn từ trên xuống bằng HTML Canvas: r(θ,t) = R + x(t)·k·cos(2θ),
  với x(t) lấy từ mảng trajectory (animation chậm lại để nhìn thấy). Nếu broke = true thì chạy hiệu
  ứng vỡ ly (chỉ là hoạt ảnh ảo). Hiển thị time_to_break_s và steady_amplitude.

TAB 3 – Bộ ly nước: 6 ly, mỗi ly có thanh trượt lượng nước 0–300 ml. Gọi POST /glass cho từng ly,
  hiển thị tần số + tên nốt + độ lệch cent. Bấm vào ly thì phát đúng tần số đó bằng Web Audio API
  (OscillatorNode). Có ô nhập f0 và k (mặc định 900 và 0.011).

TAB 4 – Hiệu chuẩn: bảng nhập số liệu thật (water_ml, f_hz), tối thiểu 3 hàng. Nút "Khớp" gọi
  POST /fit, vẽ điểm đo + đường mô hình, hiện f0, k, R² và bảng sai số % từng điểm; có nút "Dùng
  f0, k này cho Tab 3 và 5".

TAB 5 – Chơi nhạc: chọn bài (twinkle / ode_to_joy / happy_birthday) và nốt chủ. Gọi POST /song, hiện
  "công thức rót nước" (mỗi ly: nốt, ml nước, feasible) và nút "Phát cả bài" phát các nốt theo
  mảng sequence bằng Web Audio. Nếu all_feasible = false thì cảnh báo và gợi ý suggested_max_tonic_midi.

TAB 6 (tuỳ chọn) – Máy dò: dùng micro (getUserMedia + AnalyserNode, tự tương quan) hiện tần số đo
  được và nốt gần nhất.

Yêu cầu: xử lý lỗi (hiện thông báo khi API trả 422 hoặc server đang "ngủ", có spinner khi chờ),
URL backend để trong 1 hằng số ở đầu file để dễ đổi.
---
