import streamlit as st
import easyocr
import pandas as pd
import json
import numpy as np
from PIL import Image, ImageEnhance

# --- CẤU HÌNH QUY LUẬT ---
BONG_DUONG = {0:5, 1:6, 2:7, 3:8, 4:9, 5:0, 6:1, 7:2, 8:3, 9:4}
BONG_AM = {0:7, 1:4, 2:9, 3:6, 4:1, 5:8, 6:3, 7:0, 8:5, 9:2}
HIEU_CHART = {0: [0,11,22,33,44,55,66,77,88,99], 1: [9,10,21,32,43,54,65,76,87,98],
              2: [8,19,20,31,42,53,64,75,86,97], 3: [7,18,29,30,41,52,63,74,85,96],
              4: [6,17,28,39,40,51,62,73,84,95], 5: [5,16,27,38,49,50,61,72,83,94],
              6: [4,15,26,37,48,59,60,71,82,93], 7: [3,14,25,36,47,58,69,70,81,92],
              8: [2,13,24,35,46,57,68,79,80,91], 9: [1,12,23,34,45,56,67,78,89,90]}

st.set_page_config(page_title="BANG 3 VT GAN", layout="wide")
st.title("📊 BANG 3 VT GAN - BẢN CẬP NHẬT TIẾP NỐI")

if 'db' not in st.session_state:
    st.session_state.db = {"bang_b_points": [], "last_gdb_full": "", "history": [], "max_scores": {"dau": 0, "duoi": 0, "tong": 0, "hieu": 0, "cham": 0}}

@st.cache_resource
def load_ocr():
    return easyocr.Reader(['en'], gpu=False)

def get_hieu(n):
    return next((h for h, nums in HIEU_CHART.items() if n in nums), 0)

def get_bang_a_flat(gdb_str):
    """Tạo 120 vị trí cho Bảng A - Bảo vệ dữ liệu nối tiếp"""
    clean_str = "".join([d for d in str(gdb_str) if d.isdigit()])
    if len(clean_str) < 5: return [0]*120
    digits = [int(d) for d in clean_str[-5:]]
    tien = []
    for step in range(12): tien.extend([(d + step) % 10 for d in digits])
    bong = []
    curr = digits
    bong.extend(curr)
    for i in range(11): 
        curr = [BONG_DUONG[d] for d in curr] if i % 2 == 0 else [BONG_AM[d] for d in curr]
        bong.extend(curr)
    res = tien[:60] + bong[:60]
    if len(res) < 120: res.extend([0] * (120 - len(res)))
    return res[:120]

def update_logic(gdb_full):
    """Hàm lõi xử lý dữ liệu tiếp nối - FIX LỖI ẢNH THỨ 2"""
    gdb_clean = "".join([d for d in str(gdb_full) if d.isdigit()])
    if len(gdb_clean) < 5: return
    gdb_clean = gdb_clean[-6:] 

    if not st.session_state.db["bang_b_points"] or len(st.session_state.db["bang_b_points"]) != 120:
        st.session_state.db["bang_b_points"] = [{"dau":1,"duoi":1,"tong":1,"hieu":1,"cham":1} for _ in range(120)]
    
    last_2 = int(gdb_clean[-2:])
    target = {"dau": int(gdb_clean[-2]), "duoi": int(gdb_clean[-1]), "tong": (int(gdb_clean[-2]) + int(gdb_clean[-1])) % 10, "hieu": get_hieu(last_2), "cham": [int(gdb_clean[-2]), int(gdb_clean[-1])]}
    rank_val, status_val = "N/A", "N/A"

    # 1. Tính toán dựa trên trạng thái cũ trước khi nạp số mới
    if st.session_state.db.get("last_gdb_full"):
        old_gdb = st.session_state.db["last_gdb_full"]
        all_a_old = get_bang_a_flat(old_gdb)
        pts_b = st.session_state.db["bang_b_points"]
        
        if len(all_a_old) == 120:
            cols = ["dau", "duoi", "tong", "hieu", "cham"]
            # LỌC TOP 3 TỪ KỲ TRƯỚC
            top3_nums = {c: [] for c in cols}
            for c in cols:
                sorted_vtri = sorted(range(120), key=lambda k: pts_b[k][c], reverse=True)[:3]
                top3_nums[c] = [all_a_old[v] for v in sorted_vtri]

            list_c_tmp = []
            for n in range(10):
                row = {"S": n}
                for c in cols:
                    row[c] = sum([pts_b[i][c] for i in range(120) if all_a_old[i] == n]) if n in top3_nums[c] else 0
                list_c_tmp.append(row)
            df_c_tmp = pd.DataFrame(list_c_tmp)

            dan_tmp = []
            for i in range(100):
                x, y = i // 10, i % 10
                score = df_c_tmp.iloc[x]["dau"] + df_c_tmp.iloc[y]["duoi"] + df_c_tmp.iloc[(x+y)%10]["tong"] + df_c_tmp.iloc[get_hieu(i)]["hieu"]
                score += (df_c_tmp.iloc[x]["cham"] * 2) if x == y else (df_c_tmp.iloc[x]["cham"] + df_c_tmp.iloc[y]["cham"])
                dan_tmp.append({"SO": f"{i:02d}", "DIEM": score})
            
            df_rank = pd.DataFrame(dan_tmp).sort_values("DIEM", ascending=True).reset_index(drop=True)
            find_idx = df_rank[df_rank["SO"] == f"{last_2:02d}"].index
            if len(find_idx) > 0:
                rank_val = int(find_idx[0]) + 1
                status_val = "A" if rank_val <= 79 else "T"

            # 2. Cập nhật điểm Bảng B tịnh tiến
            for i in range(120):
                val = all_a_old[i]; p = pts_b[i]
                for key in ["dau", "duoi", "tong", "hieu"]:
                    p[key] = 0 if val == target[key] else p[key] + 1
                p["cham"] = 0 if val in target["cham"] else p["cham"] + 1

    # Lưu lại lịch sử và mốc kỳ hiện tại
    st.session_state.db["last_gdb_full"] = gdb_clean
    st.session_state.db["history"].insert(0, {"Số về": f"{last_2:02d}", "Vị trí": rank_val, "Trạng thái": status_val, "GĐB Full": gdb_clean})

# --- SIDEBAR ---
with st.sidebar:
    st.header("⚙️ ĐIỀU KHIỂN")
    uploaded_json = st.file_uploader("📂 Load file .Json", type=["json"])
    if uploaded_json: st.session_state.db = json.load(uploaded_json); st.success("Nạp thành công!")
    manual_gdb = st.text_input("✍️ Nhập tay GĐB:")
    if st.button("➕ Thêm thủ công"): update_logic(manual_gdb); st.rerun()
    st.divider()
    uploaded_file = st.file_uploader("📸 Load ảnh tiếp theo", type=["png", "jpg", "jpeg"])
    if st.button("🔍 QUÉT ẢNH NỐI TIẾP"):
        if uploaded_file:
            with st.spinner("Đang quét dữ liệu nối tiếp..."):
                img = ImageEnhance.Contrast(Image.open(uploaded_file).convert('RGB')).enhance(2.5)
                results = load_ocr().readtext(np.array(img))
                found = []
                for (bbox, text, prob) in results:
                    clean = "".join([d for d in text if d.isdigit()])
                    if 5 <= len(clean) <= 6:
                        found.append({"val": clean, "x": (bbox[0][0]+bbox[2][0])/2, "y": (bbox[0][1]+bbox[2][1])/2})
                # Sắp xếp theo dòng trước, cột sau
                found.sort(key=lambda k: (k['y'] // 45, k['x']))
                for item in found: update_logic(item['val'])
                st.success(f"Đã nạp thêm {len(found)} kỳ!")
                st.rerun()
    if st.button("❌ RESET DỮ LIỆU"): st.session_state.db = {"bang_b_points": [], "last_gdb_full": "", "history": [], "max_scores": {"dau": 0, "duoi": 0, "tong": 0, "hieu": 0, "cham": 0}}; st.rerun()
    st.sidebar.download_button("💾 Lưu .Json hiện tại", json.dumps(st.session_state.db), "bang_tinh_tien_update.json")

# --- HIỂN THỊ CHÍNH (ĐẢM BẢO HIỆN ĐỦ 5 TABS) ---
if st.session_state.db.get("last_gdb_full"):
    gdb_now = st.session_state.db["last_gdb_full"]
    st.subheader(f"🛡️ Kỳ hiện tại: {gdb_now}")
    
    all_a_now = get_bang_a_flat(gdb_now)
    pts_b = st.session_state.db["bang_b_points"]
    
    # Tính Bảng C và D để hiển thị
    cols = ["dau", "duoi", "tong", "hieu", "cham"]
    top3_nums = {c: [] for c in cols}
    for c in cols:
        sorted_vtri = sorted(range(120), key=lambda k: pts_b[k][c], reverse=True)[:3]
        top3_nums[c] = [all_a_now[v] for v in sorted_vtri]

    list_c = []
    for n in range(10):
        row = {"Số": n}
        for c in cols:
            score = sum([pts_b[i][c] for i in range(120) if all_a_now[i] == n]) if n in top3_nums[c] else 0
            row[c.capitalize()] = score
        list_c.append(row)
    df_c = pd.DataFrame(list_c)

    dan_d = []
    for i in range(100):
        x, y = i // 10, i % 10
        score = df_c.iloc[x]["Dau"] + df_c.iloc[y]["Duoi"] + df_c.iloc[(x+y)%10]["Tong"] + df_c.iloc[get_hieu(i)]["Hieu"]
        score += (df_c.iloc[x]["Cham"] * 2) if x == y else (df_c.iloc[x]["Cham"] + df_c.iloc[y]["Cham"])
        dan_d.append({"SO": f"{i:02d}", "DIEM": int(score)})
    df_dan = pd.DataFrame(dan_d).sort_values("DIEM", ascending=True)

    c1, c2 = st.columns(2)
    with c1: st.text_area("Dàn 1 (Thấp lên cao):", " ".join(df_dan.head(49)["SO"].tolist()), height=100)
    with c2: st.text_area("Dàn 2 (Thấp lên cao):", " ".join(df_dan.head(64)["SO"].tolist()), height=100)

    tabs = st.tabs(["🕒 Lịch sử", "🎲 Bảng B (Thống kê)", "🗂️ Bảng C (Top 3)", "🎲 Bảng D", "📊 Bảng A"])
    with tabs[0]: st.dataframe(st.session_state.db["history"], use_container_width=True, hide_index=True)
    with tabs[1]:
        st.subheader("📊 Thống kê Top 3")
        st.table(pd.DataFrame([{"TRANG THAI": l, **{c.upper(): f"{pts_b[sorted(range(120), key=lambda k: pts_b[k][c], reverse=True)[i]][c]} (VT:{sorted(range(120), key=lambda k: pts_b[k][c], reverse=True)[i]+1}, Số:{all_a_now[sorted(range(120), key=lambda k: pts_b[k][c], reverse=True)[i]]})" for c in cols}} for i, l in enumerate(["Cao nhat", "Cao nhi", "Cao 3"])]))
        st.divider()
        st.dataframe(pd.DataFrame([{"VT": i+1, "Số": all_a_now[i], "Đầu": pts_b[i]["dau"], "Đuôi": pts_b[i]["duoi"], "Tổng": pts_b[i]["tong"], "Hiệu": pts_b[i]["hieu"], "Chạm": pts_b[i]["cham"]} for i in range(120)]), use_container_width=True, hide_index=True)
    with tabs[2]: st.table(df_c)
    with tabs[3]: st.dataframe(df_dan.set_index("SO").T, use_container_width=True)
    with tabs[4]:
        ca1, ca2 = st.columns(2)
        ca1.write("Bảng Tiến"); ca1.table(pd.DataFrame(np.array(all_a_now[:60]).reshape(10, 6)))
        ca2.write("Bảng Bóng"); ca2.table(pd.DataFrame(np.array(all_a_now[60:]).reshape(12, 5)))
else:
    st.info("👋 Hãy load dữ liệu để bắt đầu.")
