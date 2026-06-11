import streamlit as st
from web_server import WebSocketManager
import time
import requests

# ---------- Streamlit UI ----------
st.set_page_config(page_title="智能家居实时监控", layout="wide")
st.title("🏠 智能家居控制中心")

# 初始化 WebSocket 管理器（只启动一次）
if "ws_manager" not in st.session_state:
    st.session_state.ws_manager = WebSocketManager()
    st.session_state.ws_manager.start()

# 从队列获取最新数据（线程安全，在主线程中执行）
current_data = st.session_state.ws_manager.get_latest_data()
#print(current_data)
# 安全地获取基础数据，提供默认值
god_eye_connected = current_data.get('god_eye_connected', False)
pan = current_data.get('pan', 0.0)
tilt = current_data.get('tilt', 0.0)
timestamp = current_data.get('timestamp', None)

# 获取扩展传感器数据
device_status = current_data.get('device_status', {})
sta_ip = current_data.get('sta_ip', {})
ai_mode = current_data.get('ai_mode', {})
vst = current_data.get('vst', {})
qr_data = current_data.get('qr_data', '')

# ========== 显示连接状态 ==========
st.subheader("📡 设备连接状态")
col1, col2, col3 = st.columns(3)
with col1:
    st.metric("神眼连接状态", "✅ 已连接" if god_eye_connected else "❌ 未连接")
with col2:
    if device_status:
        error_cnt = device_status.get('error_cnt', -1)
        st.metric("通信错误次数", f"{error_cnt}")
with col3:
    if timestamp:
        elapsed = time.time() - timestamp if timestamp else 0
        st.metric("数据延迟", f"{elapsed:.1f}秒")

# ========== 显示云台数据 ==========
st.subheader("🎮 云台控制")
col1, col2 = st.columns(2)
with col1:
    st.metric("水平角度 (Pan)", f"{pan:.1f}°")
with col2:
    st.metric("垂直角度 (Tilt)", f"{tilt:.1f}°")

# 云台控制滑块
if god_eye_connected:
    col1, col2, col3 = st.columns([2, 2, 1])
    with col1:
        new_pan = st.slider("Pan 角度", 0.0, 180.0, pan, 0.1, key="pan_slider")
    with col2:
        new_tilt = st.slider("Tilt 角度", 0.0, 90.0, tilt, 0.1, key="tilt_slider")
    with col3:
        if st.button("应用", key="apply_pan_tilt"):
            try:
                response = requests.put(
                    "http://localhost:8000/api/god_eye/pan_tilt",
                    json={"command": {"pan": new_pan, "tilt": new_tilt}},
                    timeout=5
                )
                if response.status_code == 200:
                    st.success("云台设置成功")
                else:
                    st.error("云台设置失败")
            except Exception as e:
                st.error(f"请求失败: {str(e)}")

# ========== 显示IP地址信息 ==========
st.subheader("🌐 网络信息")
# 触发IP更新按钮
if st.button("🔄 刷新IP地址", key="refresh_ip"):
    try:
        # 触发STA IP更新
        requests.post("http://localhost:8000/api/sensor/trigger/sta_ip", timeout=5)
        st.info("已触发IP地址更新，请等待数据推送")
    except Exception as e:
        st.error(f"触发失败: {str(e)}")
if sta_ip:
    st.metric("STA IP:", sta_ip)


else:
    st.info("IP地址数据尚未可用（需要触发更新）")

# ========== 显示AI模式 ==========
st.subheader("🤖 AI模式")
if ai_mode:
    net_mode = ai_mode.get('net', -1)
    ai_mode_val = ai_mode.get('mode', -1)

    mode_names = {
        0: "正常模式",
        1: "猫狗检测",
        2: "人脸检测",
        3: "颜色检测",
        4: "人脸识别",
        5: "二维码识别"
    }

    col1, col2 = st.columns(2)
    with col1:
        st.metric("网络状态", f"{net_mode}")
    with col2:
        mode_name = mode_names.get(ai_mode_val, f"未知({ai_mode_val})")
        st.metric("AI模式", mode_name)
else:
    st.info("AI模式数据尚未可用")

# ========== 显示语音设置 ==========
st.subheader("🔊 神眼语音参数")
# 触发语音设置更新按钮
if st.button("🔄 刷新语音参数", key="refresh_voice"):
    try:
        requests.post("http://localhost:8000/api/sensor/trigger/vst", timeout=5)
        st.info("已触发语音设置更新，请等待数据推送")
    except Exception as e:
        st.error(f"触发失败: {str(e)}")
if vst:
    voice = vst.get('voice', -1)
    speed = vst.get('speed', -1)
    tone = vst.get('tone', -1)

    col1, col2, col3 = st.columns(3)
    with col1:
        st.metric("音量", f"{voice}")
    with col2:
        st.metric("语速", f"{speed}")
    with col3:
        st.metric("语调", f"{tone}")
else:
    st.info("语音设置数据尚未可用（需要触发更新）")

# ========== 显示二维码数据 ==========
st.subheader("📱 二维码识别")
if qr_data:
    st.text_area("二维码内容", qr_data, height=100)

    # 触发二维码更新按钮
    if st.button("🔄 刷新二维码数据", key="refresh_qr"):
        try:
            requests.post("http://localhost:8000/api/sensor/trigger/qr_data", timeout=5)
            st.info("已触发二维码数据更新，请等待数据推送")
        except Exception as e:
            st.error(f"触发失败: {str(e)}")
else:
    st.info("暂无二维码数据（需要触发更新）")

# ========== 传感器状态监控 ==========
st.subheader("📊 传感器状态监控")
if st.button("查看传感器状态", key="view_sensor_status"):
    try:
        response = requests.get("http://localhost:8000/api/sensor/status", timeout=5)
        if response.status_code == 200:
            status_data = response.json()
            if status_data.get('code') == 200:
                sensors = status_data.get('data', {})

                # 以表格形式显示传感器状态
                status_rows = []
                for name, info in sensors.items():
                    status_rows.append({
                        "传感器": name,
                        "状态": info.get('state', 'unknown'),
                        "更新间隔(秒)": info.get('update_interval', 0),
                        "需触发": "是" if info.get('requires_trigger', False) else "否",
                        "最后更新": time.strftime('%H:%M:%S', time.localtime(info.get('last_update', 0)))
                    })

                st.dataframe(status_rows, width='stretch')
            else:
                st.error(f"获取状态失败: {status_data.get('message', '未知错误')}")
        else:
            st.error("请求失败")
    except Exception as e:
        st.error(f"获取传感器状态失败: {str(e)}")

# ========== 底部信息 ==========
st.divider()
col1, col2 = st.columns(2)
with col1:
    st.caption(f"最后更新时间: {time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(timestamp)) if timestamp else 'N/A'}")
with col2:
    st.caption("✨ 数据由 FastAPI WebSocket 主动推送，界面自动更新")

# 定期刷新以检查新数据（在主线程中安全调用）
time.sleep(0.5)  # 增加刷新间隔，减少CPU占用
st.rerun()