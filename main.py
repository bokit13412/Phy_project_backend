"""
CỐC HÁT LAB - Backend vật lí (FastAPI)
Đề 7: Ly thuỷ tinh biết hát - Dao động cưỡng bức & Cộng hưởng

Các endpoint (POST, nhận/trả JSON):
  /resonance      Đường cộng hưởng A(f), f_res, Q, độ rộng đỉnh, pha
  /time_response  Dao động của ly theo thời gian (giải ODE bằng RK45), thời điểm "vỡ" ảo
  /glass          Mực nước (ml) -> tần số riêng -> nốt nhạc gần nhất
  /fit            Khớp số liệu thật (nước, f) -> f0, k, R², sai số
  /song           Chọn bài hát -> lượng nước cần rót cho từng ly
GET /health       Kiểm tra server còn sống

Chạy thử: uvicorn main:app --reload      (rồi mở http://127.0.0.1:8000/docs)
"""
import math
from typing import List, Optional

import numpy as np
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from scipy.integrate import solve_ivp
from scipy.optimize import curve_fit

app = FastAPI(title="Cốc Hát Lab API", version="1.0")

# Bắt buộc: cho phép web frontend (Lovable, v0, Bolt...) gọi vào từ mọi domain
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# ----------------------------------------------------------------------------
# HÀM VẬT LÍ DÙNG CHUNG
# ----------------------------------------------------------------------------
NOTE_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]


def midi_to_freq(m: float) -> float:
    """Số MIDI -> tần số (Hz). A4 = MIDI 69 = 440 Hz."""
    return 440.0 * 2 ** ((m - 69) / 12)


def freq_to_note(f: float) -> dict:
    """Tần số -> nốt gần nhất, độ lệch (cent)."""
    midi_float = 69 + 12 * math.log2(f / 440.0)
    m = round(midi_float)
    return {
        "name": f"{NOTE_NAMES[m % 12]}{m // 12 - 1}",
        "midi": m,
        "nearest_hz": round(midi_to_freq(m), 2),
        "cents": round(100 * (midi_float - m), 1),  # >0: cao hơn nốt, <0: thấp hơn
    }


def water_freq(h_ml: float, f0: float, k: float) -> float:
    """Mô hình thực nghiệm: f(h) = f0 / sqrt(1 + k*h). h tính bằng ml."""
    return f0 / math.sqrt(1 + k * h_ml)


def water_for_freq(f: float, f0: float, k: float) -> float:
    """Giải ngược: lượng nước (ml) để ly có tần số f."""
    return (f0 ** 2 / f ** 2 - 1) / k


def gain(r: np.ndarray, q: float) -> np.ndarray:
    """Hệ số khuếch đại A/A_tĩnh theo r = f/f0, hệ số phẩm chất Q.
    G = 1 / sqrt((1 - r²)² + (r/Q)²)   (từ A(w) = (F0/m)/sqrt((w0²-w²)²+(2*gamma*w)²))
    """
    return 1.0 / np.sqrt((1 - r ** 2) ** 2 + (r / q) ** 2)


# ----------------------------------------------------------------------------
# 1) ĐƯỜNG CỘNG HƯỞNG
# ----------------------------------------------------------------------------
class ResonanceRequest(BaseModel):
    f0: float = Field(800, gt=0, description="Tần số riêng của ly (Hz)")
    q: float = Field(100, gt=0.1, le=5000, description="Hệ số phẩm chất Q (ma sát nhỏ -> Q lớn)")
    static_disp: float = Field(1.0, gt=0, description="Độ lệch tĩnh F0/(m*w0²), tỉ lệ với lực cưỡng bức")
    f_min: Optional[float] = Field(None, gt=0, description="Mặc định 0,5*f0")
    f_max: Optional[float] = Field(None, gt=0, description="Mặc định 1,5*f0")
    n_points: int = Field(400, ge=50, le=2000)


@app.post("/resonance")
def resonance(req: ResonanceRequest):
    f_lo = req.f_min if req.f_min else 0.5 * req.f0
    f_hi = req.f_max if req.f_max else 1.5 * req.f0
    if f_lo >= f_hi:
        raise HTTPException(422, "f_min phải nhỏ hơn f_max")

    # Lưới tần số: đều + dày thêm quanh f0 (vì đỉnh rất hẹp khi Q lớn)
    width = req.f0 / req.q
    base = np.linspace(f_lo, f_hi, req.n_points)
    dense = np.linspace(max(f_lo, req.f0 - 5 * width), min(f_hi, req.f0 + 5 * width), 300)
    f = np.unique(np.concatenate([base, dense]))

    r = f / req.f0
    g = gain(r, req.q)
    phase = np.degrees(np.arctan2(r / req.q, 1 - r ** 2))  # 0° -> 180°

    # Công thức đúng cho đỉnh: r_res² = 1 - 1/(2Q²), G_max = 2Q²/sqrt(4Q²-1)
    if req.q > 1 / math.sqrt(2):
        f_res = req.f0 * math.sqrt(1 - 1 / (2 * req.q ** 2))
        g_max = 2 * req.q ** 2 / math.sqrt(4 * req.q ** 2 - 1)
    else:
        f_res, g_max = None, 1.0  # ma sát quá lớn: không có đỉnh cộng hưởng

    return {
        "f_res": f_res,
        "gain_max": g_max,
        "amplitude_max": g_max * req.static_disp,
        "q": req.q,
        "bandwidth_hz": width,  # độ rộng đỉnh ở mức nửa công suất ≈ f0/Q
        "curve": [
            {"f": float(fi), "gain": float(gi), "amplitude": float(gi * req.static_disp),
             "phase_deg": float(pi)}
            for fi, gi, pi in zip(f, g, phase)
        ],
    }


# ----------------------------------------------------------------------------
# 2) DAO ĐỘNG THEO THỜI GIAN (giải ODE bằng RK45)
# ----------------------------------------------------------------------------
class TimeRequest(BaseModel):
    f0: float = Field(800, gt=0, description="Tần số riêng (Hz)")
    q: float = Field(100, gt=0.1, le=5000)
    drive_freq: float = Field(800, gt=0, description="Tần số loa phát (Hz)")
    static_disp: float = Field(1.0, gt=0)
    periods: int = Field(80, ge=5, le=250, description="Số chu kì riêng cần mô phỏng")
    break_amplitude: Optional[float] = Field(None, gt=0, description="Biên độ làm ly 'vỡ' (cùng đơn vị static_disp)")


@app.post("/time_response")
def time_response(req: TimeRequest):
    # Thời gian không thứ nguyên tau = w0*t ; r = f/f0
    # Phương trình:  x'' + x'/Q + x = cos(r*tau)   (x tính theo đơn vị static_disp)
    r = req.drive_freq / req.f0
    w0 = 2 * math.pi * req.f0

    def rhs(tau, y):
        return [y[1], math.cos(r * tau) - y[1] / req.q - y[0]]

    t_end = 2 * math.pi * req.periods
    n = min(req.periods * 16, 4000)
    tau_eval = np.linspace(0, t_end, n)
    sol = solve_ivp(rhs, (0, t_end), [0.0, 0.0], t_eval=tau_eval,
                    method="RK45", rtol=1e-8, atol=1e-10)
    if not sol.success:
        raise HTTPException(500, "Không giải được phương trình vi phân")

    x = sol.y[0] * req.static_disp
    t_s = sol.t / w0

    time_to_break = None
    if req.break_amplitude is not None:
        idx = np.where(np.abs(x) >= req.break_amplitude)[0]
        if idx.size:
            time_to_break = float(t_s[idx[0]])

    steady = float(req.static_disp * gain(np.array([r]), req.q)[0])
    return {
        "steady_amplitude": steady,                     # biên độ khi đã ổn định (lí thuyết)
        "max_amplitude_reached": float(np.max(np.abs(x))),
        "build_up_time_s": 2 * req.q / w0,              # hằng số thời gian tăng/giảm biên độ = 2Q/w0
        "time_to_break_s": time_to_break,               # None = chưa vỡ
        "broke": time_to_break is not None,
        "trajectory": [{"t": float(a), "x": float(b)} for a, b in zip(t_s, x)],
    }


# ----------------------------------------------------------------------------
# 3) LƯỢNG NƯỚC -> TẦN SỐ -> NỐT NHẠC
# ----------------------------------------------------------------------------
class GlassRequest(BaseModel):
    f0: float = Field(800, gt=0, description="Tần số ly rỗng (Hz), lấy từ /fit")
    k: float = Field(0.011, gt=0, description="Hệ số khớp (1/ml), lấy từ /fit")
    water_ml: float = Field(100, ge=0)
    capacity_ml: float = Field(300, gt=0)


@app.post("/glass")
def glass(req: GlassRequest):
    if req.water_ml > req.capacity_ml:
        raise HTTPException(422, "Lượng nước vượt sức chứa của ly")
    f = water_freq(req.water_ml, req.f0, req.k)
    return {"frequency": f, "note": freq_to_note(f), "fill_percent": 100 * req.water_ml / req.capacity_ml}


# ----------------------------------------------------------------------------
# 4) KHỚP SỐ LIỆU THẬT
# ----------------------------------------------------------------------------
class FitPoint(BaseModel):
    water_ml: float = Field(ge=0)
    f_hz: float = Field(gt=0)


class FitRequest(BaseModel):
    points: List[FitPoint] = Field(min_length=3, description="Ít nhất 3 cặp (nước, f) đo được")


@app.post("/fit")
def fit(req: FitRequest):
    h = np.array([p.water_ml for p in req.points], dtype=float)
    f = np.array([p.f_hz for p in req.points], dtype=float)

    def model(hh, f0, k):
        return f0 / np.sqrt(1 + k * hh)

    i0, i1 = int(np.argmin(h)), int(np.argmax(h))
    f0_guess = float(f[i0])
    k_guess = ((f0_guess / f[i1]) ** 2 - 1) / h[i1] if h[i1] > h[i0] else 0.01
    try:
        popt, _ = curve_fit(model, h, f, p0=[f0_guess, max(k_guess, 1e-4)],
                            bounds=([0, 0], [np.inf, np.inf]), maxfev=10000)
    except Exception:
        raise HTTPException(422, "Không khớp được: kiểm tra lại số liệu (cần các mức nước khác nhau)")

    f0, k = float(popt[0]), float(popt[1])
    pred = model(h, f0, k)
    ss_res = float(np.sum((f - pred) ** 2))
    ss_tot = float(np.sum((f - np.mean(f)) ** 2))
    r2 = 1 - ss_res / ss_tot if ss_tot > 0 else 1.0
    return {
        "f0": f0, "k": k, "r_squared": r2,
        "rmse_hz": math.sqrt(ss_res / len(f)),
        "points": [
            {"water_ml": float(a), "f_measured": float(b), "f_model": float(c),
             "error_percent": float(100 * (c - b) / b)}
            for a, b, c in zip(h, f, pred)
        ],
    }


# ----------------------------------------------------------------------------
# 5) BÀI HÁT -> CÔNG THỨC RÓT NƯỚC
# ----------------------------------------------------------------------------
# Các bài tính theo nửa cung so với nốt chủ (tonic)
SONGS = {
    "twinkle": [0, 0, 7, 7, 9, 9, 7, 5, 5, 4, 4, 2, 2, 0],
    "ode_to_joy": [4, 4, 5, 7, 7, 5, 4, 2, 0, 0, 2, 4, 4, 2, 2],
    "happy_birthday": [0, 0, 2, 0, 5, 4, 0, 0, 2, 0, 7, 5, 0, 0, 12, 9, 5, 4, 2, 10, 10, 9, 5, 7, 5],
}


class SongRequest(BaseModel):
    song: Optional[str] = Field("twinkle", description="twinkle | ode_to_joy | happy_birthday")
    semitones: Optional[List[int]] = Field(None, description="Hoặc tự nhập dãy nốt (nửa cung so với nốt chủ)")
    tonic_midi: int = Field(72, ge=36, le=96, description="Nốt chủ (MIDI). 72 = C5")
    f0: float = Field(900, gt=0)
    k: float = Field(0.011, gt=0)
    capacity_ml: float = Field(300, gt=0)


@app.post("/song")
def song(req: SongRequest):
    seq = req.semitones if req.semitones else SONGS.get(req.song or "")
    if not seq:
        raise HTTPException(422, f"Không có bài này. Chọn: {list(SONGS)} hoặc tự nhập 'semitones'")

    uniq = sorted(set(seq))  # mỗi nốt khác nhau cần 1 ly
    glasses = []
    for s in uniq:
        f = midi_to_freq(req.tonic_midi + s)
        if f >= req.f0:
            glasses.append({"semitone": s, "note": freq_to_note(f)["name"], "frequency": round(f, 2),
                            "water_ml": None, "feasible": False,
                            "reason": "Nốt cao hơn tần số ly rỗng, cần ly có f0 cao hơn hoặc hạ nốt chủ"})
            continue
        h = water_for_freq(f, req.f0, req.k)
        ok = h <= req.capacity_ml
        glasses.append({"semitone": s, "note": freq_to_note(f)["name"], "frequency": round(f, 2),
                        "water_ml": round(h, 1), "feasible": ok,
                        "reason": None if ok else "Cần nhiều nước hơn sức chứa của ly"})

    # Gợi ý nốt chủ cao nhất mà vẫn rót được nốt cao nhất của bài (chừa ~2% dưới f0)
    top = max(seq)
    max_tonic = math.floor(69 + 12 * math.log2(req.f0 * 0.98 / 440.0)) - top
    index_of = {g["semitone"]: i for i, g in enumerate(glasses)}
    return {
        "glasses": glasses,                          # danh sách ly cần chuẩn bị
        "sequence": [index_of[s] for s in seq],      # thứ tự gõ (chỉ số trong 'glasses')
        "all_feasible": all(g["feasible"] for g in glasses),
        "suggested_max_tonic_midi": max_tonic,
    }


# ----------------------------------------------------------------------------
@app.get("/health")
def health():
    return {"status": "ok"}
