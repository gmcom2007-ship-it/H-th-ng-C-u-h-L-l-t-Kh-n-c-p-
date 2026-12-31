# -*- coding: utf-8 -*-
"""
MÔ PHỎNG KỸ THUẬT HỆ THỐNG CỨU HỘ LŨ LỤT LAI GHÉP 5G - LoRa (ĐỘI VVTT - WIC 2026)
================================================================================
MINH BẠCH DỮ LIỆU:
- Toàn bộ kết quả là DỮ LIỆU MÔ PHỎNG / TỔNG HỢP KỸ THUẬT (Synthetic Model Outputs)
  chạy từ các mô hình vật lý và toán học tiêu chuẩn công khai; KHÔNG PHẢI số liệu
  đo thực địa từ nhà mạng hay hiện trường bão lũ.
- Mọi tham số giả định bảo thủ (công suất phát, suy hao mưa lũ/vỏ hộp, dòng rò mạch,
  dung lượng ô mạng 4G/5G) đều được khai báo trực tiếp trong mã nguồn.

Chạy lại: python demo_simulation_5g_lora_VVTT.py
Đầu ra:   simulation_results_VVTT.json, simulation_metrics_VVTT.csv
"""

import csv
import json
import math
import random
from typing import Dict, List, Tuple

SEED = 42
random.seed(SEED)

# ==============================================================================
# 1. THAM SỐ GIẢ ĐỊNH ĐƯỢC KHAI BÁO TƯỜNG MINH
# ==============================================================================
FREQ_MHZ = 922.0             # Tham số mô phỏng trong dải 920-923 MHz (AS923-2)
BW_HZ = 125_000.0            # Băng thông kênh LoRa 125 kHz
CR = 1                       # Coding rate 4/5 (CR = 1 theo công thức Semtech)
PREAMBLE_SYM = 8             # Độ dài preamble chuẩn
HEADER_EXPLICIT = 0          # Explicit header
CRC_ON = 1                   # Bật kiểm tra lỗi CRC
PAYLOAD_BYTES = 25           # Khung 25B: ID(2)+Lat(4)+Lon(4)+Status(1)+People(1)+Bat(1)+Seq(2)+Meta(2)+Ts(4)+HMAC4(4)

# Quỹ đường truyền bảo thủ (tránh phóng đại tầm phủ lý tưởng)
P_TX_DBM = 14.0              # 25 mW (giả định bảo thủ; cần đối chiếu giới hạn ERP/EIRP pháp lý hiện hành trước khi phát thật)
G_TX_DBI = 0.0               # Anten tích hợp gọn trong vỏ phao nổi RescuePod
G_RX_DBI = 2.0               # Anten omni trên Relay UAV / Gateway
L_CABLE_DB = 1.5             # Suy hao cáp, đầu nối RF và mismatch do nước bám vỏ
NF_DB = 6.0                  # Hệ số nhiễu máy thu giả định (mức điển hình dòng SX126x)
FADE_MARGIN_DB = 12.0        # Biên dự phòng fading bảo thủ cho môi trường mưa bão

SNR_REQ_DB = {
    7: -7.5,
    8: -10.0,
    9: -12.5,
    10: -15.0,
    11: -17.5,
    12: -20.0,
}

# Pin RescuePod tối ưu khối lượng thả UAV (~160-200 g toàn bộ hộp)
CELL_CAPACITY_MAH = 2000.0   # 1 cell Li-ion 18650 3.7V loại 2000 mAh
USABLE_FACTOR = 0.75         # Dự phòng nhiệt độ mưa lạnh, lão hóa và ngắt áp bảo vệ
USABLE_MAH = CELL_CAPACITY_MAH * USABLE_FACTOR


# ==============================================================================
# 2. TẦNG VẬT LÝ LoRa (CÔNG THỨC CHUẨN SEMTECH SX126x / AN1200.22)
# ==============================================================================
def lora_time_on_air_ms(sf: int, bw_hz: float = BW_HZ, payload_bytes: int = PAYLOAD_BYTES,
                        cr: int = CR, preamble_sym: int = PREAMBLE_SYM,
                        explicit_header: int = HEADER_EXPLICIT, crc: int = CRC_ON) -> float:
    t_sym_ms = (2 ** sf) / bw_hz * 1000.0
    de = 1 if t_sym_ms > 16.0 else 0  # Low Data Rate Optimization khi Tsym > 16 ms
    t_preamble = (preamble_sym + 4.25) * t_sym_ms
    num = 8 * payload_bytes - 4 * sf + 28 + 16 * crc - 20 * explicit_header
    den = 4 * (sf - 2 * de)
    payload_symb_nb = 8 + max(math.ceil(num / den) * (cr + 4), 0)
    return t_preamble + payload_symb_nb * t_sym_ms


def lora_rx_sensitivity_dbm(sf: int, bw_hz: float = BW_HZ, nf_db: float = NF_DB) -> float:
    # S = -174 + 10*log10(BW) + NF + SNR_min
    return -174.0 + 10.0 * math.log10(bw_hz) + nf_db + SNR_REQ_DB[sf]


def compute_lora_phy_table() -> List[Dict]:
    rows = []
    for sf in range(7, 13):
        toa = lora_time_on_air_ms(sf)
        sens = lora_rx_sensitivity_dbm(sf)
        max_allowable_pl = P_TX_DBM + G_TX_DBI + G_RX_DBI - L_CABLE_DB - sens - FADE_MARGIN_DB
        rows.append({
            "sf": sf,
            "t_sym_ms": round((2 ** sf) / BW_HZ * 1000.0, 2),
            "toa_25B_ms": round(toa, 2),
            "snr_min_db": SNR_REQ_DB[sf],
            "sensitivity_dbm": round(sens, 2),
            "max_path_loss_with_12dB_margin": round(max_allowable_pl, 2),
        })
    return rows


# ==============================================================================
# 3. LINK BUDGET & VÙNG FRESNEL (ITU-R P.525 FSPL + LOG-DISTANCE BẢO THỦ)
# ==============================================================================
def fspl_db(dist_km: float, freq_mhz: float = FREQ_MHZ) -> float:
    return 20.0 * math.log10(max(dist_km, 1e-4)) + 20.0 * math.log10(freq_mhz) + 32.44


def path_loss_model_db(dist_km: float, n: float, l_extra_db: float, d0_km: float = 0.1) -> float:
    if dist_km <= d0_km:
        return fspl_db(dist_km) + l_extra_db
    return fspl_db(d0_km) + 10.0 * n * math.log10(dist_km / d0_km) + l_extra_db


def fresnel_r1_midpoint_m(dist_km: float, freq_mhz: float = FREQ_MHZ) -> float:
    freq_ghz = freq_mhz / 1000.0
    return 17.32 * math.sqrt((dist_km / 4.0) / freq_ghz)


def compute_link_budget_curves() -> Dict:
    distances_km = [0.2, 0.5, 1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 8.0, 10.0, 12.0]
    eirp_eff = P_TX_DBM + G_TX_DBI + G_RX_DBI - L_CABLE_DB

    # Giả định suy hao thực tế trong mưa lũ đô thị/bán đô thị:
    # - Gateway thấp 5 m bị nhà, cây ngập nước chắn (n=3.3, L_extra=14 dB)
    # - Relay UAV 100 m giảm che chắn nhưng vẫn chịu mưa lớn, vỏ hộp IP67, lệch phân cực (n=2.6, L_extra=14 dB)
    scenarios = {
        "ground_gw_5m": {"label": "Gateway mặt đất 5m (n=3.3, L_extra=14dB)", "n": 3.3, "extra": 14.0},
        "uav_relay_100m": {"label": "Relay UAV 100m (n=2.6, L_extra=14dB)", "n": 2.6, "extra": 14.0},
    }

    curves = {}
    max_reliable_range = {}

    for key, cfg in scenarios.items():
        pts = []
        for d in distances_km:
            pl = path_loss_model_db(d, cfg["n"], cfg["extra"])
            rssi = eirp_eff - pl
            pts.append({
                "dist_km": d,
                "path_loss_db": round(pl, 2),
                "rssi_dbm": round(rssi, 2),
                "margin_sf7_db": round(rssi - lora_rx_sensitivity_dbm(7), 2),
                "margin_sf9_db": round(rssi - lora_rx_sensitivity_dbm(9), 2),
                "margin_sf12_db": round(rssi - lora_rx_sensitivity_dbm(12), 2),
                "fresnel_r1_m": round(fresnel_r1_midpoint_m(d), 2),
            })
        curves[key] = pts

        max_reliable_range[key] = {}
        for sf in [7, 9, 10, 12]:
            d_max = 0.05
            sens = lora_rx_sensitivity_dbm(sf)
            for step in range(1, 2501):
                d_test = step * 0.01  # bước 10 m tới 25 km
                rssi = eirp_eff - path_loss_model_db(d_test, cfg["n"], cfg["extra"])
                if rssi - sens >= FADE_MARGIN_DB:
                    d_max = d_test
                else:
                    break
            max_reliable_range[key][f"SF{sf}"] = round(d_max, 2)

    return {"curves": curves, "max_reliable_range_km": max_reliable_range, "fade_margin_db": FADE_MARGIN_DB}


# ==============================================================================
# 4. MÔ PHỎNG VA CHẠM GÓI MONTE CARLO (ALOHA VS. 3 KÊNH + ADR + BACKOFF)
# ==============================================================================
def simulate_lora_collisions(num_nodes: int, sim_duration_s: float = 3600.0,
                             report_interval_s: float = 60.0, trials: int = 10,
                             mode: str = "baseline") -> Dict:
    rng = random.Random(SEED + num_nodes * 17 + (1 if mode == "proposed" else 0))
    toa_map = {sf: lora_time_on_air_ms(sf) / 1000.0 for sf in (7, 8, 9)}

    unique_msgs_total = 0
    unique_msgs_ok = 0
    crit_msgs_total = 0
    crit_msgs_ok = 0

    for _ in range(trials):
        air_events: Dict[Tuple[int, int], List[Tuple[float, float, int, int, bool]]] = {}
        trial_non_crit = 0
        trial_crit = 0

        if mode == "baseline":
            for nid in range(num_nodes):
                is_crit = (nid % 5 == 0)
                t = rng.uniform(0, report_interval_s)
                seq = 0
                while t < sim_duration_s:
                    air_events.setdefault((0, 9), []).append((t, t + toa_map[9], nid, seq, is_crit))
                    if is_crit:
                        trial_crit += 1
                    else:
                        trial_non_crit += 1
                    t += rng.expovariate(1.0 / report_interval_s)
                    seq += 1
        else:
            for nid in range(num_nodes):
                is_crit = (nid % 5 == 0)
                u = rng.random()
                sf = 7 if u < 0.50 else (8 if u < 0.80 else 9)
                t = rng.uniform(0, report_interval_s)
                seq = 0
                while t < sim_duration_s:
                    ch = rng.randint(0, 2)
                    air_events.setdefault((ch, sf), []).append((t, t + toa_map[sf], nid, seq, is_crit))
                    if is_crit:
                        trial_crit += 1
                        ch2 = (ch + rng.randint(1, 2)) % 3
                        t2 = t + rng.uniform(2.0, 6.0)
                        if t2 < sim_duration_s:
                            air_events.setdefault((ch2, sf), []).append((t2, t2 + toa_map[sf], nid, seq, True))
                    else:
                        trial_non_crit += 1
                    t += max(5.0, rng.expovariate(1.0 / report_interval_s))
                    seq += 1

        non_crit_ok_set = set()
        crit_ok_set = set()
        for evs in air_events.values():
            evs.sort(key=lambda x: x[0])
            m = len(evs)
            collided_flags = [False] * m
            max_end_before = -1.0
            for i in range(m):
                s_i, e_i = evs[i][0], evs[i][1]
                if i > 0 and max_end_before > s_i:
                    collided_flags[i] = True
                if e_i > max_end_before:
                    max_end_before = e_i
            min_start_after = float("inf")
            for i in range(m - 1, -1, -1):
                s_i, e_i = evs[i][0], evs[i][1]
                if i < m - 1 and min_start_after < e_i:
                    collided_flags[i] = True
                if s_i < min_start_after:
                    min_start_after = s_i
            for i in range(m):
                if not collided_flags[i]:
                    _, _, nid, seq, is_crit = evs[i]
                    if is_crit:
                        crit_ok_set.add((nid, seq))
                    else:
                        non_crit_ok_set.add((nid, seq))

        unique_msgs_total += (trial_non_crit + trial_crit)
        unique_msgs_ok += (len(non_crit_ok_set) + len(crit_ok_set))
        crit_msgs_total += trial_crit
        crit_msgs_ok += len(crit_ok_set)

    assert unique_msgs_ok <= unique_msgs_total
    assert crit_msgs_ok <= crit_msgs_total

    G_base = (num_nodes / report_interval_s) * toa_map[9]
    pdr_theory = math.exp(-2.0 * G_base) * 100.0

    return {
        "num_nodes": num_nodes,
        "mode": mode,
        "pdr_pct": round(unique_msgs_ok / unique_msgs_total * 100.0, 2),
        "critical_pdr_pct": round(crit_msgs_ok / crit_msgs_total * 100.0, 2),
        "theory_aloha_pdr_pct": round(pdr_theory, 2) if mode == "baseline" else None,
        "channel_load_G": round(G_base, 4),
    }


def compute_collision_study() -> List[Dict]:
    results = []
    for n in [10, 50, 100, 200, 500]:
        b = simulate_lora_collisions(n, mode="baseline")
        p = simulate_lora_collisions(n, mode="proposed")
        results.append({
            "num_nodes": n,
            "baseline_pdr_pct": b["pdr_pct"],
            "baseline_theory_pct": b["theory_aloha_pdr_pct"],
            "baseline_crit_pdr_pct": b["critical_pdr_pct"],
            "proposed_pdr_pct": p["pdr_pct"],
            "proposed_crit_pdr_pct": p["critical_pdr_pct"],
            "channel_load_G_single_ch": b["channel_load_G"],
        })
    return results


# ==============================================================================
# 5. NGÂN SÁCH NĂNG LƯỢNG & TUỔI THỌ PIN RESCUEPOD (BẢO THỦ, SÁT THỰC TẾ)
# ==============================================================================
def compute_battery_profiles() -> List[Dict]:
    # Giả định bảo thủ cho mạch mẫu PCB/module tích hợp trong điều kiện mưa nhiều mây:
    I_sleep_mA = 0.25          # ESP32 deep sleep + SX1262 sleep + LDO + dòng rò cảm biến/RTC
    I_mcu_active_mA = 50.0     # ESP32 active xử lý
    I_tx_14dbm_mA = 50.0       # SX1262 Tx @ 14 dBm (tính cả hao hụt DC-DC/LDO)
    I_rx_ack_mA = 8.0          # SX1262 Rx window chờ ACK
    I_gps_mA = 35.0            # Module GPS khi thu vệ tinh
    I_oled_mA = 12.0           # Màn hình OLED 0.96 inch luôn sáng
    I_beacon_pulse_mA = 60.0   # LED công suất + còi báo hiệu

    toa_sf9_s = lora_time_on_air_ms(9) / 1000.0
    profiles = []

    i_naive = 38.0 + I_gps_mA + I_oled_mA + 0.5
    profiles.append({
        "mode": "Không tối ưu (GPS + OLED luôn bật)",
        "avg_current_mA": round(i_naive, 3),
        "battery_life_hours": round(USABLE_MAH / i_naive, 1),
        "battery_life_days": round((USABLE_MAH / i_naive) / 24.0, 2),
        "assumption": "MCU thức ~38 mA + GPS 35 mA + OLED 12 mA + Tx tb 0.5 mA",
    })

    # Tiêu chuẩn: gửi 5 phút/tin, GPS bật 25s mỗi 15 phút (mưa mây), LED chớp 20ms/5s
    t_tx_cycle, t_gps_cycle = 300.0, 900.0
    i_tx_avg = ((I_mcu_active_mA * 0.20) + (I_tx_14dbm_mA * toa_sf9_s) + (I_rx_ack_mA * 2.0)) / t_tx_cycle
    i_gps_avg = (I_gps_mA * 25.0) / t_gps_cycle
    i_beacon_avg = (I_beacon_pulse_mA * 0.02) / 5.0
    i_std = I_sleep_mA + i_tx_avg + i_gps_avg + i_beacon_avg
    profiles.append({
        "mode": "Ngủ sâu Tiêu chuẩn (5 phút/tin, GPS/15 phút)",
        "avg_current_mA": round(i_std, 3),
        "battery_life_hours": round(USABLE_MAH / i_std, 1),
        "battery_life_days": round((USABLE_MAH / i_std) / 24.0, 2),
        "assumption": "LoRa SF9, Sleep 250 µA, GPS fix 25s/15p, LED 20ms/5s",
    })

    # Khẩn cấp SOS: gửi 1 phút/tin, GPS bật 25s mỗi 5 phút, LED+còi 60ms/4s
    t_tx_sos, t_gps_sos = 60.0, 300.0
    i_tx_sos = ((I_mcu_active_mA * 0.20) + (I_tx_14dbm_mA * toa_sf9_s) + (I_rx_ack_mA * 2.0)) / t_tx_sos
    i_gps_sos = (I_gps_mA * 25.0) / t_gps_sos
    i_beacon_sos = (I_beacon_pulse_mA * 0.06) / 4.0
    i_sos = I_sleep_mA + i_tx_sos + i_gps_sos + i_beacon_sos
    profiles.append({
        "mode": "Khẩn cấp Cấp 1 SOS (1 phút/tin, GPS/5 phút)",
        "avg_current_mA": round(i_sos, 3),
        "battery_life_hours": round(USABLE_MAH / i_sos, 1),
        "battery_life_days": round((USABLE_MAH / i_sos) / 24.0, 2),
        "assumption": "LoRa SF9, Sleep 250 µA, GPS fix 25s/5p, LED/còi 60ms/4s",
    })

    return profiles


# ==============================================================================
# 6. MÔ HÌNH THAM SỐ ĐƯỜNG LÊN 5G eMBB VS. 4G NGHẼN TẢI & ĐỘ TRỄ
# ==============================================================================
def compute_5g_vs_4g_model() -> Dict:
    loads = [0.2, 0.4, 0.6, 0.75, 0.85, 0.92]
    req_adaptive_1080p = 8.0   # Mbps (H.265 1080p + thermal ROI + telemetry)
    req_raw_4k = 25.0          # Mbps

    cap_4g_cell = 32.0         # UL thực dụng cả ô 4G 20 MHz FDD (giả định mô hình)
    cap_5g_cell = 130.0        # UL thực dụng cả ô 5G 100 MHz TDD tỷ lệ UL bảo thủ (giả định mô hình)
    rows = []
    for rho in loads:
        eff_ue = 1.0 + 14.0 * (rho ** 2)
        ul_4g = cap_4g_cell * (1.0 - 0.15 * rho) / eff_ue
        ul_5g_be = cap_5g_cell * (1.0 - 0.12 * rho) / eff_ue
        ul_5g_slice = max(15.0, ul_5g_be * 0.9)

        def e2e_latency(base_rtt_ms: float, avail_mbps: float, demand_mbps: float, ai_ms: float = 25.0):
            if avail_mbps <= demand_mbps:
                return None  # Nghẽn bão hòa - luồng 8 Mbps bị giật/rớt khung, cần hạ độ phân giải
            util = demand_mbps / avail_mbps
            queue_ms = base_rtt_ms * (util / (1.0 - util))
            return round(min(2500.0, base_rtt_ms + queue_ms + 40.0 + ai_ms), 1)

        rows.append({
            "cell_load_pct": int(rho * 100),
            "ul_4g_mbps": round(ul_4g, 2),
            "ul_5g_be_mbps": round(ul_5g_be, 2),
            "ul_5g_slice_mbps": round(ul_5g_slice, 2),
            "req_adaptive_1080p_mbps": req_adaptive_1080p,
            "req_raw_4k_mbps": req_raw_4k,
            "lat_4g_ms": e2e_latency(35.0, ul_4g, req_adaptive_1080p),
            "lat_5g_be_ms": e2e_latency(14.0, ul_5g_be, req_adaptive_1080p),
            "lat_5g_slice_ms": e2e_latency(10.0, ul_5g_slice, req_adaptive_1080p),
            "status_4g": "Đạt" if ul_4g > req_adaptive_1080p else "Nghẽn (<8 Mbps)",
            "status_5g_be": "Đạt" if ul_5g_be > req_adaptive_1080p else "Nghẽn (<8 Mbps)",
            "status_5g_slice": "Đạt (QoS)",
        })

    drop_drift_analysis = []
    for wind_ms in [2.0, 4.0, 6.0, 8.0]:
        t_fall = math.sqrt(2 * 6.0 / 9.81)
        drift_wind_m = 0.22 * wind_ms * t_fall
        drop_drift_analysis.append({
            "wind_ms": wind_ms,
            "fall_time_6m_s": round(t_fall, 2),
            "err_local_loop_30ms_m": round(4.0 * 0.03 + drift_wind_m, 2),
            "err_5g_slice_100ms_m": round(4.0 * 0.10 + drift_wind_m, 2),
            "err_4g_congested_600ms_m": round(4.0 * 0.60 + drift_wind_m, 2),
        })

    return {"load_curves": rows, "drop_drift_analysis": drop_drift_analysis}


# ==============================================================================
# 7. MÔ PHỎNG KỊCH BẢN CỨU HỘ KHÉP KÍN (12 CỤM NẠN NHÂN TỔNG HỢP + 1.000 MẪU FIFO)
# ==============================================================================
def run_closed_loop_rescue_scenario() -> Dict:
    gw_x, gw_y = 2000.0, 2000.0
    base_x, base_y = 250.0, 350.0
    boat_speed_mps = 4.2   # ~15.1 km/h
    service_time_min = 6.0

    victims = [
        {"id": "RP-01", "x": 1150, "y": 1400, "priority": 1, "label": "SOS Y tế (Người già)", "people": 3, "wait_min": 18, "zone": "Mái tôn khu A"},
        {"id": "RP-02", "x": 2850, "y": 1100, "priority": 2, "label": "Cần nước & thực phẩm", "people": 4, "wait_min": 12, "zone": "Tầng 2 khu B"},
        {"id": "RP-03", "x": 3450, "y": 2900, "priority": 1, "label": "SOS Y tế (Trẻ em, nước dâng)", "people": 2, "wait_min": 25, "zone": "Mái ngói khu C"},
        {"id": "RP-04", "x": 900,  "y": 2950, "priority": 2, "label": "Đang đói / cần thuốc", "people": 2, "wait_min": 10, "zone": "Sân thượng khu D"},
        {"id": "RP-05", "x": 2350, "y": 2650, "priority": 1, "label": "SOS Y tế (Chấn thương)", "people": 1, "wait_min": 30, "zone": "Gò đất khu E"},
        {"id": "RP-06", "x": 1600, "y": 3350, "priority": 2, "label": "Cần nước uống", "people": 5, "wait_min": 15, "zone": "Mái nhà khu F"},
        {"id": "RP-07", "x": 3100, "y": 1950, "priority": 1, "label": "SOS Y tế (Nước lút mái)", "people": 4, "wait_min": 22, "zone": "Cụm nhà khu G"},
        {"id": "RP-08", "x": 650,  "y": 1900, "priority": 2, "label": "Đang đói / tạm an toàn", "people": 3, "wait_min": 8,  "zone": "Tầng 2 khu H"},
        {"id": "RP-09", "x": 2150, "y": 950,  "priority": 2, "label": "Cần nước & lương thực", "people": 2, "wait_min": 14, "zone": "Đường cao khu I"},
        {"id": "RP-10", "x": 3600, "y": 1450, "priority": 1, "label": "SOS Y tế (Phụ nữ mang thai)", "people": 2, "wait_min": 28, "zone": "Nhà ngập sâu khu J"},
        {"id": "RP-11", "x": 1400, "y": 2250, "priority": 2, "label": "Cần pin / nước", "people": 3, "wait_min": 11, "zone": "Sân thượng khu K"},
        {"id": "RP-12", "x": 2700, "y": 3500, "priority": 2, "label": "Cần thực phẩm", "people": 6, "wait_min": 9,  "zone": "Nhà cộng đồng khu L"},
    ]

    eirp_eff = P_TX_DBM + G_TX_DBI + G_RX_DBI - L_CABLE_DB
    noise_floor = -174.0 + 10.0 * math.log10(BW_HZ) + NF_DB
    for v in victims:
        d_km = math.hypot(v["x"] - gw_x, v["y"] - gw_y) / 1000.0
        pl = path_loss_model_db(d_km, n=2.6, l_extra_db=14.0)
        rssi = eirp_eff - pl
        sf = 7 if d_km < 1.3 else (8 if d_km < 2.2 else 9)
        v["dist_to_gw_km"] = round(d_km, 2)
        v["rssi_dbm"] = round(rssi, 1)
        v["snr_db"] = round(rssi - noise_floor, 1)
        v["sf"] = sf
        v["toa_ms"] = round(lora_time_on_air_ms(sf), 1)
        v["link_margin_db"] = round(rssi - lora_rx_sensitivity_dbm(sf), 1)
        v["score"] = round((100.0 if v["priority"] == 1 else 30.0) + v["people"] * 5.0 + v["wait_min"] * 0.8, 1)

    def simulate_order(order_list: List[Dict], label: str) -> Dict:
        boats = [
            {"name": "Xuồng A", "x": base_x, "y": base_y, "time_min": 0.0, "dist_km": 0.0, "route": []},
            {"name": "Xuồng B", "x": base_x, "y": base_y, "time_min": 0.0, "dist_km": 0.0, "route": []},
        ]
        log = []
        for v in order_list:
            boat = min(boats, key=lambda b: b["time_min"])
            d_km = math.hypot(v["x"] - boat["x"], v["y"] - boat["y"]) / 1000.0
            arrival = boat["time_min"] + (d_km * 1000.0) / boat_speed_mps / 60.0
            boat["x"], boat["y"] = v["x"], v["y"]
            boat["dist_km"] += d_km
            boat["time_min"] = arrival + service_time_min
            boat["route"].append(v["id"])
            log.append({"id": v["id"], "boat": boat["name"], "priority": v["priority"], "arrival_min": round(arrival, 1), "dist_leg_km": round(d_km, 2)})
        crit_arrivals = [e["arrival_min"] for e in log if e["priority"] == 1]
        for b in boats:
            b["time_min"] = round(b["time_min"], 1)
            b["dist_km"] = round(b["dist_km"], 2)
        return {
            "strategy": label,
            "avg_critical_arrival_min": round(sum(crit_arrivals) / len(crit_arrivals), 1),
            "max_critical_arrival_min": round(max(crit_arrivals), 1),
            "total_mission_min": round(max(b["time_min"] for b in boats), 1),
            "total_distance_km": round(sum(b["dist_km"] for b in boats), 2),
            "boats": boats,
            "log": log,
        }

    # Trung bình không thiên lệch qua 1.000 hoán vị FIFO ngẫu nhiên (không có tín hiệu phân loại mức khẩn cấp)
    rng_mc = random.Random(SEED + 99)
    mc_avg_crit, mc_max_crit, mc_tot_min, mc_tot_km = [], [], [], []
    for _ in range(1000):
        perm = list(victims)
        rng_mc.shuffle(perm)
        r = simulate_order(perm, "Random FIFO")
        mc_avg_crit.append(r["avg_critical_arrival_min"])
        mc_max_crit.append(r["max_critical_arrival_min"])
        mc_tot_min.append(r["total_mission_min"])
        mc_tot_km.append(r["total_distance_km"])

    fifo_mc_summary = {
        "strategy": "Trung bình 1.000 kịch bản FIFO ngẫu nhiên (không phân loại SOS)",
        "avg_critical_arrival_min": round(sum(mc_avg_crit) / len(mc_avg_crit), 1),
        "max_critical_arrival_min": round(sum(mc_max_crit) / len(mc_max_crit), 1),
        "total_mission_min": round(sum(mc_tot_min) / len(mc_tot_min), 1),
        "total_distance_km": round(sum(mc_tot_km) / len(mc_tot_km), 2),
    }

    # Điều phối ưu tiên động từ Dashboard 5G-LoRa
    boats = [
        {"name": "Xuồng A", "x": base_x, "y": base_y, "time_min": 0.0, "dist_km": 0.0, "route": []},
        {"name": "Xuồng B", "x": base_x, "y": base_y, "time_min": 0.0, "dist_km": 0.0, "route": []},
    ]
    pending = [dict(v) for v in victims]
    prio_log = []
    while pending:
        boat = min(boats, key=lambda b: b["time_min"])
        pending.sort(key=lambda v: v["score"] - (math.hypot(v["x"] - boat["x"], v["y"] - boat["y"]) / 1000.0) * 10.0, reverse=True)
        v = pending.pop(0)
        d_km = math.hypot(v["x"] - boat["x"], v["y"] - boat["y"]) / 1000.0
        arrival = boat["time_min"] + (d_km * 1000.0) / boat_speed_mps / 60.0
        boat["x"], boat["y"] = v["x"], v["y"]
        boat["dist_km"] += d_km
        boat["time_min"] = arrival + service_time_min
        boat["route"].append(v["id"])
        prio_log.append({"id": v["id"], "boat": boat["name"], "priority": v["priority"], "arrival_min": round(arrival, 1), "dist_leg_km": round(d_km, 2)})

    crit_p = [e["arrival_min"] for e in prio_log if e["priority"] == 1]
    for b in boats:
        b["time_min"] = round(b["time_min"], 1)
        b["dist_km"] = round(b["dist_km"], 2)

    prio_res = {
        "strategy": "Ưu tiên 5G-LoRa Dashboard",
        "avg_critical_arrival_min": round(sum(crit_p) / len(crit_p), 1),
        "max_critical_arrival_min": round(max(crit_p), 1),
        "total_mission_min": round(max(b["time_min"] for b in boats), 1),
        "total_distance_km": round(sum(b["dist_km"] for b in boats), 2),
        "boats": boats,
        "log": prio_log,
    }

    return {
        "grid_size_m": 4000,
        "gateway_pos": {"x": gw_x, "y": gw_y, "alt_m": 100},
        "base_pos": {"x": base_x, "y": base_y},
        "victims": victims,
        "dispatch_fifo_mc1000": fifo_mc_summary,
        "dispatch_priority": prio_res,
    }


def main():
    phy_table = compute_lora_phy_table()
    link_budget = compute_link_budget_curves()
    collisions = compute_collision_study()
    battery = compute_battery_profiles()
    net_5g = compute_5g_vs_4g_model()
    rescue = run_closed_loop_rescue_scenario()

    output = {
        "meta": {
            "project": "VVTT - WIC-2026 Flood Rescue 5G-LoRa Hybrid",
            "data_type": "DỮ LIỆU MÔ PHỎNG / TỔNG HỢP KỸ THUẬT (Synthetic Model Outputs)",
            "random_seed": SEED,
            "freq_mhz": FREQ_MHZ,
            "bw_khz": BW_HZ / 1000.0,
            "payload_bytes": PAYLOAD_BYTES,
            "p_tx_dbm": P_TX_DBM,
            "fade_margin_db": FADE_MARGIN_DB,
            "usable_battery_mah": USABLE_MAH,
        },
        "lora_phy": phy_table,
        "link_budget": link_budget,
        "collision_study": collisions,
        "battery_profiles": battery,
        "net_5g_vs_4g": net_5g,
        "rescue_scenario": rescue,
    }

    with open("simulation_results_VVTT.json", "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, indent=2)

    with open("simulation_metrics_VVTT.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["SECTION", "METRIC", "PARAM", "VALUE", "UNIT", "NOTE"])
        for r in phy_table:
            w.writerow(["LoRa_PHY", f"SF{r['sf']}", "ToA_25B", r["toa_25B_ms"], "ms", f"Sens={r['sensitivity_dbm']} dBm; MaxPL(12dB M)={r['max_path_loss_with_12dB_margin']} dB"])
        for sc_k, ranges in link_budget["max_reliable_range_km"].items():
            for sf_k, val in ranges.items():
                w.writerow(["Link_Budget_MaxRange", sc_k, sf_k, val, "km", f"Margin>={FADE_MARGIN_DB}dB, Ptx={P_TX_DBM}dBm"])
        for r in collisions:
            w.writerow(["Collision_Baseline", f"N={r['num_nodes']}", "PDR", r["baseline_pdr_pct"], "%", f"Theory={r['baseline_theory_pct']}%"])
            w.writerow(["Collision_Proposed", f"N={r['num_nodes']}", "PDR", r["proposed_pdr_pct"], "%", f"CritPDR={r['proposed_crit_pdr_pct']}%"])
        for b in battery:
            w.writerow(["Battery_Life", b["mode"], "Life_days", b["battery_life_days"], "days", f"I_avg={b['avg_current_mA']} mA (2000mAh*0.75)"])
        for n5 in net_5g["load_curves"]:
            w.writerow(["5G_vs_4G", f"Load={n5['cell_load_pct']}%", "UL_4G_vs_5GBE_vs_5GSlice", f"{n5['ul_4g_mbps']} / {n5['ul_5g_be_mbps']} / {n5['ul_5g_slice_mbps']}", "Mbps", f"4G={n5['status_4g']}; 5G-BE={n5['status_5g_be']}"])
        f_mc = rescue["dispatch_fifo_mc1000"]
        p_res = rescue["dispatch_priority"]
        w.writerow(["Rescue_Dispatch", "FIFO_MC1000", "Avg_Crit_Arrival", f_mc["avg_critical_arrival_min"], "min", f"Max={f_mc['max_critical_arrival_min']} min; Dist={f_mc['total_distance_km']} km"])
        w.writerow(["Rescue_Dispatch", "Priority_5G_LoRa", "Avg_Crit_Arrival", p_res["avg_critical_arrival_min"], "min", f"Max={p_res['max_critical_arrival_min']} min; Dist={p_res['total_distance_km']} km"])

    print("=== LORA PHY (25B, BW=125kHz, CR=4/5, NF=6dB) ===")
    for r in phy_table:
        print(f"  SF{r['sf']:2d}: Tsym={r['t_sym_ms']:5.2f} ms | ToA={r['toa_25B_ms']:7.2f} ms | Sens={r['sensitivity_dbm']:6.2f} dBm | MaxPL(12dB M)={r['max_path_loss_with_12dB_margin']:.2f} dB")

    print("\n=== MAX RELIABLE RANGE (Margin >= 12 dB, Ptx=14 dBm, L_extra=14 dB) ===")
    for k, v in link_budget["max_reliable_range_km"].items():
        print(f"  {k}: {v}")

    print("\n=== COLLISION STUDY (T_rep=60s, 25B, 10 trials) ===")
    for r in collisions:
        print(f"  N={r['num_nodes']:3d}: Base={r['baseline_pdr_pct']:5.2f}% (Theory {r['baseline_theory_pct']:5.2f}%) | Prop={r['proposed_pdr_pct']:5.2f}% | PropCrit={r['proposed_crit_pdr_pct']:5.2f}%")

    print("\n=== BATTERY LIFE (18650 2000mAh, 75% usable = 1500mAh) ===")
    for b in battery:
        print(f"  {b['mode']}: {b['avg_current_mA']} mA -> {b['battery_life_hours']} h ({b['battery_life_days']} ngày)")

    print("\n=== 5G VS 4G PARAMETRIC MODEL ===")
    for r in net_5g["load_curves"]:
        print(f"  Load {r['cell_load_pct']:2d}%: 4G={r['ul_4g_mbps']:5.2f} Mbps ({r['lat_4g_ms']}ms [{r['status_4g']}]) | 5G-BE={r['ul_5g_be_mbps']:5.2f} Mbps ({r['lat_5g_be_ms']}ms [{r['status_5g_be']}]) | 5G-Slice={r['ul_5g_slice_mbps']:5.2f} Mbps ({r['lat_5g_slice_ms']}ms)")

    print("\n=== RESCUE DISPATCH (12 cụm nạn nhân giả lập, 2 xuồng, 1000 MC FIFO) ===")
    print(f"  FIFO MC1000: Avg Cấp 1 = {rescue['dispatch_fifo_mc1000']['avg_critical_arrival_min']} phút | Max Cấp 1 = {rescue['dispatch_fifo_mc1000']['max_critical_arrival_min']} phút | Tổng = {rescue['dispatch_fifo_mc1000']['total_mission_min']} phút | Quãng đường = {rescue['dispatch_fifo_mc1000']['total_distance_km']} km")
    print(f"  Priority:    Avg Cấp 1 = {rescue['dispatch_priority']['avg_critical_arrival_min']} phút | Max Cấp 1 = {rescue['dispatch_priority']['max_critical_arrival_min']} phút | Tổng = {rescue['dispatch_priority']['total_mission_min']} phút | Quãng đường = {rescue['dispatch_priority']['total_distance_km']} km")
    print("  Priority Routes:", [(b['name'], b['route'], b['time_min'], b['dist_km']) for b in rescue['dispatch_priority']['boats']])
    print("  Victim RSSI/SF sample:", [(v['id'], v['dist_to_gw_km'], v['rssi_dbm'], v['sf'], v['link_margin_db']) for v in rescue['victims'][:4]])


if __name__ == "__main__":
    main()
