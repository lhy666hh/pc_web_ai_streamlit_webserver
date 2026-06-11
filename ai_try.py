import time

import streamlit as st
import os
from openai import OpenAI
from datetime import datetime
import json
import re
from role_tts import speak_non_blocking
from web_server import GodEyeAPI,WebSocketManager
import requests
from god_eye_stream import GodEyeStream
import socket
import ipaddress
from streamlit_autorefresh import st_autorefresh
API_BASE_URL = "http://localhost:8004"
#count = st_autorefresh(interval=1000, key="auto-refresh")#自动刷新页面脚本函数
# AI 模式映射
AI_MODES = {
    "不检测 (Normal)": 0,
    "猫狗检测 (Cat/Dog)": 1,
    "人脸检测 (Face)": 2,
    "颜色检测 (Color)": 3,
    "人脸识别 (Reface)": 4,
    "二维码识别 (QR)": 5
}
RGB_MODES = {
    "关灯":1,
    "红灯":2,
    "白灯":3,
    "蓝灯":4,
    "随机灯":5,
    "流水灯":6,
    "呼吸灯":9,
}
#生成会话标识函数
def generate_session_name():
    return datetime.now().strftime("%Y-%m-%d_%H-%M-%S")



# 初始化 WebSocket 管理器（只启动一次）
if "ws_manager" not in st.session_state:
    st.session_state.ws_manager = WebSocketManager()
    st.session_state.ws_manager.start()

# 从队列获取最新数据（线程安全，在主线程中执行）
current_data = st.session_state.ws_manager.get_latest_data()
#print(current_data)
# 安全地获取基础数据，提供默认值
god_eye_connected = current_data.get('god_eye_connected', False)
home_rgb_connected = current_data.get('home_rgb_connected', False)
pan = float(current_data.get('pan', 0.0))
tilt = float(current_data.get('tilt', 0.0))
timestamp = current_data.get('timestamp', None)

# 获取扩展传感器数据
device_status = current_data.get('device_status', {})
sta_ip = current_data.get('sta_ip', '0.0.0.0')
ai_mode = current_data.get('ai_mode', {})
vst = current_data.get('vst', {})
qr_data = current_data.get('qr_data', '')
rgb = current_data.get('rgb', {})
temperature_rh = current_data.get('temperature_rh', 0.0)

#初始化聊天信息
if 'messages' not in st.session_state:
    st.session_state.messages = []

#昵称
if 'hk_name' not in st.session_state:
    st.session_state.hk_name = "小美"

#性格描述
if 'hk_character' not in st.session_state:
    st.session_state.hk_character = "活泼可爱的台湾妹妹"

#会话标识
if 'hk_current_session' not in st.session_state:
    # 获取当前系统时间并 格式化时间
    st.session_state.hk_current_session = generate_session_name()

# 初始化 API 客户端
if 'api' not in st.session_state:
    st.session_state.api = GodEyeAPI(API_BASE_URL)
api = st.session_state.api

# 初始化参数
if 'serial_ports' not in st.session_state:
    st.session_state.serial_ports = api.get_serial_ports()

if 'ip_data' not in st.session_state:
    st.session_state.ip_data = {"STA":sta_ip,"AP":"192.168.4.1"}
if 'ai_mode' not in st.session_state:
    st.session_state.ai_mode = 1
if 'rgb_mode' not in st.session_state:
    st.session_state.rgb_mode = 1
# 添加摄像头IP状态管理
if 'camera_ip' not in st.session_state:
    st.session_state.camera_ip = "192.168.1.4"

# 初始化
if 'stream' not in st.session_state:
    st.session_state.stream = GodEyeStream(camera_ip="192.168.1.4")
if 'latest_frame' not in st.session_state:
    st.session_state.latest_frame = None
# 添加视频流运行状态标记
if 'stream_running' not in st.session_state:
    st.session_state.stream_running = False

# 初始化状态
if 'last_update' not in st.session_state:
    st.session_state.last_update = 0
#更新ipdata值
if st.session_state.ip_data["STA"] != sta_ip:
    st.session_state.ip_data["STA"] = sta_ip


def get_local_ip():
    """获取本机局域网IP地址"""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        # 不需要真正连接，只是创建一个UDP连接来获取本地IP
        s.connect(('8.8.8.8', 80))
        ip = s.getsockname()[0]
    except Exception:
        ip = '127.0.0.1'
    finally:
        s.close()
    return ip


def is_same_subnet(ip1: str, ip2: str, subnet_mask: str = "255.255.255.0") -> bool:
    """
    判断两个IP是否在同一网段

    Args:
        ip1: 第一个IP地址
        ip2: 第二个IP地址
        subnet_mask: 子网掩码，默认 255.255.255.0

    Returns:
        bool: 是否在同一网段
    """
    try:
        # 创建网络对象
        network1 = ipaddress.IPv4Network(f"{ip1}/{subnet_mask}", strict=False)
        network2 = ipaddress.IPv4Network(f"{ip2}/{subnet_mask}", strict=False)

        # 判断两个IP的网络地址是否相同
        return network1.network_address == network2.network_address
    except Exception as e:
        print(f"IP地址比较失败: {e}")
        return False


def check_camera_network_status(camera_ip: str) -> dict:
    """
    检查摄像头网络状态

    Args:
        camera_ip: 摄像头IP地址

    Returns:
        dict: 包含网络状态信息
    """
    local_ip = get_local_ip()
    same_subnet = is_same_subnet(local_ip, camera_ip)

    return {
        "local_ip": local_ip,
        "camera_ip": camera_ip,
        "same_subnet": same_subnet,
        "message": "✅ 在同一网段" if same_subnet else f"⚠️ 不在同一网段（本机: {local_ip}）"
    }




#print("---------->重新执行此文件，渲染展示页面")




st.set_page_config(
    page_title="智能管家",
    page_icon="☠️",
    layout="wide",
    initial_sidebar_state="expanded",
    menu_items={
        'Get Help': 'https://www.baidu.com',
        'About': "# This is a AI Manager"
    }
)

# 添加 JavaScript 自动刷新脚本（仅刷新数据，不重载页面）
st.markdown(
    """
    <script>
    // 静默刷新：只触发 Streamlit rerun，不刷新整个页面
    function silentRefresh() {
        // 通过修改 URL hash 触发 Streamlit 重新运行
        const currentHash = window.location.hash;
        window.location.hash = currentHash === '#refresh' ? '#refresh2' : '#refresh';
    }

    // 每2秒执行一次静默刷新
    setInterval(silentRefresh, 2000);
    </script>
    """,
    unsafe_allow_html=True
)

#保存会话信息函数
def save_session_info():
    if st.session_state.hk_current_session:
        # 构建新的会话对象
        session_data = {
            "hk_name": st.session_state.hk_name,
            "hk_character": st.session_state.hk_character,
            "hk_current_session": st.session_state.hk_current_session,
            "messages": st.session_state.messages
        }

        # 如果sessions目录不存在，则创建
        if not os.path.exists("sessions"):
            os.mkdir("sessions")

        # 保存会话数据
        with open(f"sessions/{st.session_state.hk_current_session}.json", "w", encoding="utf-8") as f:
            json.dump(session_data, f, ensure_ascii=False, indent=2)

#加载所有的会话信息函数
def load_all_sessions():
    sessions_list = []
    #加载sessions目录下的文件
    if os.path.exists("sessions"):
        file_list = os.listdir("sessions")
        for filename in file_list:
            if filename.endswith(".json"):
                sessions_list.append(filename[:-5:1])#截取文件名
    sessions_list.sort(reverse=True)  # 排序，时间降序
    return sessions_list

#加载指定会话信息
def load_session(session_name):
    try:
        if os.path.exists(f"sessions/{session_name}.json"):
            #读取会话数据
            with open(f"sessions/{session_name}.json", "r", encoding="utf-8") as f:
                session_data = json.load(f)
                st.session_state.hk_name = session_data["hk_name"]
                st.session_state.hk_character = session_data["hk_character"]
                st.session_state.hk_current_session = session_data["hk_current_session"]
                st.session_state.messages = session_data["messages"]
    except Exception as e:
        st.error(f"加载会话失败：{e}")

#删除会话信息函数
def delete_session(session_name):
    try:
        if os.path.exists(f"sessions/{session_name}.json"):
            os.remove(f"sessions/{session_name}.json")#删除文件
            #如果删除当前会话，则需要更新消息列表
            if session_name == st.session_state.hk_current_session:
                st.session_state.messages = []
                st.session_state.hk_current_session = generate_session_name()
                st.rerun()
    except Exception as e:
        st.error(f"删除会话失败：{e}")


def parse_ai_response(response_text: str) -> dict:
    """
    解析AI返回的响应文本，提取交互文本、表情、动作指令

    Args:
        response_text: AI返回的原始文本

    Returns:
        dict: 包含以下键值对:
            - text: 纯交互文本（已去除表情和动作指令）
            - emojis: 提取的表情列表
            - actions: 提取的动作指令列表
            - clean_text: 仅包含文字的干净文本（无表情、无指令）
    """
    result = {
        "text": "",
        "emojis": [],
        "actions": [],
        "clean_text": ""
    }

    if not response_text or not isinstance(response_text, str):
        print("无效的响应文本")
        return result

    try:
        # 1. 提取 [ACTION] 标签中的指令
        action_pattern = r'\[ACTION\](.*?)\[/ACTION\]'
        actions = re.findall(action_pattern, response_text, re.DOTALL | re.IGNORECASE)
        result["actions"] = [action.strip().lower() for action in actions if action.strip()]

        # 2. 移除 [ACTION][/ACTION] 标签及其内容
        text_without_actions = re.sub(action_pattern, '', response_text, flags=re.DOTALL | re.IGNORECASE)

        # 3. 提取表情符号（精确的Unicode表情范围，避免误匹配中文）
        emoji_pattern = re.compile(
            "["
            "\U0001F600-\U0001F64F"  # 表情符号 (Emoticons)
            "\U0001F900-\U0001F9FF"  # 补充表情符号 (Supplemental Symbols)
            "\U0001F300-\U0001F5FF"  # 符号和象形文字 (Miscellaneous Symbols)
            "\U0001F680-\U0001F6FF"  # 交通和地图符号 (Transport and Map)
            "\U0001F1E0-\U0001F1FF"  # 国旗 (Flags)
            "\U00002600-\U000026FF"  # 杂项符号 (Miscellaneous Symbols)
            "\U00002700-\U000027BF"  # 装饰符号 (Dingbats)
            "\U0000FE00-\U0000FE0F"  # 变体选择符 (Variation Selectors)
            "\U0000200D"  # 零宽连接符 (Zero Width Joiner)
            "]+",
            flags=re.UNICODE
        )

        # 先提取表情列表
        emojis = emoji_pattern.findall(text_without_actions)
        # 过滤掉空字符串和纯空白
        result["emojis"] = [emoji for emoji in emojis if emoji and emoji.strip()]

        # 4. 移除所有表情符号，得到纯文本
        clean_text = emoji_pattern.sub('', text_without_actions)

        # 5. 清理多余的空格和换行
        clean_text = re.sub(r'\s+', ' ', clean_text)
        clean_text = clean_text.strip()

        # 6. 获取去除动作标签后的完整文本（保留表情）
        result["text"] = text_without_actions.strip()
        result["clean_text"] = clean_text

        print(f"解析结果: actions={result['actions']}, emojis={result['emojis']}, clean_text='{clean_text}'")

    except Exception as e:
        print(f"解析AI响应失败: {str(e)}")
        result["text"] = response_text
        result["clean_text"] = response_text

    return result

def update_camera_ip():
    if st.session_state.ip_data:
        for ip_type in st.session_state.ip_data.keys():
            ip = st.session_state.ip_data.get(ip_type)
            #st.text(f"{ip_type} IP : {ip}")
            # ✅ 检查网络状态
            network_status = check_camera_network_status(ip)

            # 如果在同一网段
            if network_status["same_subnet"]:
                if st.session_state.camera_ip != ip:
                    st.session_state.camera_ip = ip
                    # 如果视频流正在运行，自动重启以使用新IP
                    if 'stream' in st.session_state:
                        st.session_state.stream.stop_stream()
                        st.session_state.stream.close()
                        st.session_state.stream = GodEyeStream(camera_ip=ip)
                        if st.session_state.stream.is_stream_running():
                            st.session_state.stream.start_stream()
                            st.info("📹 视频流已使用新IP重启")




def execute_action(action_command: str):
    """
    执行从AI响应中提取的动作指令

    Args:
        action_command: 动作指令字符串，如 "light on", "light off", "camera on", "camera off" 等
    """
    if not action_command:
        return

    print(f"[执行动作] {action_command}")

    # 灯光控制
    if "light on" in action_command.lower():
        print(">>> 开灯操作")
        api.set_rgb_mode(3)

    elif "light off" in action_command.lower():
        print(">>> 关灯操作")
        api.set_rgb_mode(1)
    #灯光模式控制
    if "rgb_mode" in action_command.lower():
        # 使用正则表达式提取 rgb_mode 后面的数字
        mode_match = re.search(r'rgb_mode(\d)', action_command.lower())
        if mode_match:
            mode_number = int(mode_match.group(1))
            # 验证数字范围在 0-9 之间
            if 0 <= mode_number <= 9:
                print(f"模式设置：rgb_mode 数字：{mode_number}")
                api.set_rgb_mode(mode_number)
    # RGB 颜色值控制 - 解析 rgb_value{red:X,green:X,blue:X} 格式
    elif "rgb_value" in action_command.lower():
        try:
            # 使用正则表达式提取 RGB 值
            rgb_pattern = r'rgb_value\{red:(\d+),green:(\d+),blue:(\d+)\}'
            rgb_match = re.search(rgb_pattern, action_command.lower())

            if rgb_match:
                red_val = int(rgb_match.group(1))
                green_val = int(rgb_match.group(2))
                blue_val = int(rgb_match.group(3))

                # 验证 RGB 值范围在 0-255 之间
                if all(0 <= val <= 255 for val in [red_val, green_val, blue_val]):
                    print(f">>> 设置 RGB 颜色: R={red_val}, G={green_val}, B={blue_val}")

                    # 调用 API 设置 RGB 颜色
                    response = requests.put(
                        f"{API_BASE_URL}/api/home_rgb/rgb",
                        json={"command": {
                            "red": red_val,
                            "green": green_val,
                            "blue": blue_val
                        }},
                        timeout=5
                    )

                    if response.status_code == 200:
                        result = response.json()
                        if result.get("code") == 200:
                            print(f"✅ RGB 颜色已设置为: R={red_val}, G={green_val}, B={blue_val}")
                        else:
                            print(f"❌ RGB 颜色设置失败: {result.get('message', '未知错误')}")
                    else:
                        print(f"❌ RGB 颜色设置请求失败: HTTP {response.status_code}")
                else:
                    print(f"⚠️ RGB 值超出范围 (0-255): R={red_val}, G={green_val}, B={blue_val}")
            else:
                print("⚠️ 未找到有效的 RGB 颜色值格式")
        except Exception as e:
            print(f"❌ 解析 RGB 颜色值失败: {str(e)}")
    # 云台控制 - 解析 pan_tilt{pan:X,tilt:Y} 格式
    elif "pan_tilt" in action_command.lower():
        try:
            # 使用正则表达式提取 pan 和 tilt 值
            pan_tilt_pattern = r'pan_tilt\{pan:([\d.]+),tilt:([\d.]+)\}'
            pan_tilt_match = re.search(pan_tilt_pattern, action_command.lower())

            if pan_tilt_match:
                pan_val = float(pan_tilt_match.group(1))
                tilt_val = float(pan_tilt_match.group(2))

                # 验证云台角度范围：pan 0-180, tilt 0-90
                if 0 <= pan_val <= 180 and 0 <= tilt_val <= 90:
                    print(f">>> 设置云台角度: Pan={pan_val}°, Tilt={tilt_val}°")

                    # 调用 API 设置云台角度
                    result = api.set_pan_tilt(pan_val, tilt_val)

                    if result.get("code") == 200:
                        print(f"✅ 云台角度已设置为: Pan={pan_val}°, Tilt={tilt_val}°")
                    else:
                        print(f"❌ 云台角度设置失败: {result.get('message', '未知错误')}")
                else:
                    print(f"⚠️ 云台角度超出范围 - Pan(0-180): {pan_val}, Tilt(0-90): {tilt_val}")
            else:
                print("⚠️ 未找到有效的云台角度格式")
        except Exception as e:
            print(f"❌ 解析云台角度失败: {str(e)}")
    # ✅ 新增：摄像头控制
    elif "camera on" in action_command.lower() or "open camera" in action_command.lower():
        print(">>> 打开摄像头")
        if 'stream_running' in st.session_state and not st.session_state.stream_running:
            st.session_state.stream_running = True
            print("✅ 摄像头状态已设置为开启")

    elif "camera off" in action_command.lower() or "close camera" in action_command.lower():
        print(">>> 关闭摄像头")
        if 'stream_running' in st.session_state and st.session_state.stream_running:
            # 停止后台线程（如果有的话）
            if 'stream' in st.session_state and st.session_state.stream.is_stream_running():
                st.session_state.stream.stop_stream()
                st.session_state.stream.close()
            st.session_state.stream_running = False
            st.session_state.latest_frame = None
            print("✅ 摄像头状态已设置为关闭")

    else:
        print(f">>> 未知指令: {action_command}")


def display_rgb_color_picker():



    # 快速预设颜色按钮
    st.markdown("#### 🎨 快速预设")
    preset_cols = st.columns(6)

    presets = [
        ("🔴 红", (255, 0, 0)),
        ("🟢 绿", (0, 255, 0)),
        ("🔵 蓝", (0, 0, 255)),
        ("🟡 黄", (255, 255, 0)),
        ("🟣 紫", (128, 0, 128)),
        ("⚪ 白", (255, 255, 255)),
    ]

    for i, (label, (r, g, b)) in enumerate(presets):
        with preset_cols[i]:
            if st.button(label, width='stretch', key=f"preset_{i}"):
                try:
                    response = requests.put(
                        f"{API_BASE_URL}/api/home_rgb/rgb",
                        json={"command": {"red": r, "green": g, "blue": b}},
                        timeout=5
                    )

                    if response.status_code == 200:
                        result = response.json()
                        if result.get("code") == 200:
                            st.success(f"✅ 已设置为 {label}")
                        else:
                            st.error("❌ 设置失败")
                    else:
                        st.error("❌ 请求失败")
                except Exception as e:
                    st.error(f"❌ 设置失败: {str(e)}")

def display_sensor_panel():
    # ========== 显示连接状态 ==========
    st.subheader("📡 设备连接状态")
    col1, col2, col3 = st.columns(3)
    with col1:
        st.metric("神眼连接状态", "✅ 已连接" if god_eye_connected else "❌ 未连接")
    with col2:
        st.metric("氛围灯连接状态", "✅ 已连接" if home_rgb_connected else "❌ 未连接")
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

        col_btn1, col_btn2, col_btn3 = st.columns(3)

        with col_btn1:
            if st.button("⬅️ 左", width='stretch'):
                new_pan = min(180.0, pan + 10.0)
                api.set_pan_tilt(new_pan, tilt)
                #st.rerun()

        with col_btn2:
            if st.button("🎯 居中", width='stretch', type="primary"):
                api.set_pan_tilt(90.0, 45.0)
                #st.rerun()

        with col_btn3:
            if st.button("➡️ 右", width='stretch'):
                new_pan = max(0.0, pan - 10.0)
                api.set_pan_tilt(new_pan, tilt)
                #st.rerun()

        col_btn4, col_btn5, col_btn6 = st.columns(3)

        with col_btn4:
            if st.button("⬆️ 上", width='stretch'):
                new_tilt = min(90.0, tilt + 10.0)
                api.set_pan_tilt(pan, new_tilt)
                #st.rerun()

        with col_btn6:
            if st.button("⬇️ 下", width='stretch'):
                new_tilt = max(0.0, tilt - 10.0)
                api.set_pan_tilt(pan, new_tilt)
                #st.rerun()
    if temperature_rh:
        temperature = temperature_rh.get('temperature', -1)
        rh = temperature_rh.get('rh', -1)
        st.metric("温度", f"{temperature:.1f}°C")
        st.metric("湿度", f"{rh:.1f}%")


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

        # AI 模式选择

    if st.session_state.ai_mode:
        mode_value = st.session_state.ai_mode
        # 找到对应的索引
        default_index = 0  # 默认索引
        for idx, (name, value) in enumerate(AI_MODES.items()):
            if value == mode_value:
                default_index = idx
                break

        selected_mode_name = st.selectbox(
            "选择 AI 模式",
            options=list(AI_MODES.keys()),
            index=default_index,
            key="ai_mode_select"
        )

        if st.button("应用 AI 模式", width='stretch', type="primary", key="apply_ai_mode"):
            mode_value = AI_MODES[selected_mode_name]

            if api.set_ai_mode(mode_value).get("code", 404) == 200:
                st.session_state.ai_mode = mode_value  # 更新状态
                st.success(f"✅ AI 模式已设置为: {selected_mode_name}")


        # 识别结果显示
        st.markdown("---")
        st.markdown("#### 📱 识别结果")
        # 当AI模式为人脸识别(4)或二维码识别(5)时，按钮可点击
        is_detection_mode = AI_MODES[selected_mode_name] in [4, 5]
        # ========== 显示二维码数据 ==========
        # 触发二维码更新按钮
        if st.button("🔄 刷新二维码数据", key="refresh_qr",disabled=not is_detection_mode):
            try:
                requests.post("http://localhost:8000/api/sensor/trigger/qr_data", timeout=5)
                st.info("已触发二维码数据更新，请等待数据推送")
            except Exception as e:
                st.error(f"触发失败: {str(e)}")
        if qr_data:
            st.text_area("二维码内容", qr_data, height=100)
        else:
            st.info("暂无二维码数据（需要触发更新）")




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

    # ========== 显示语音设置 ==========
    st.subheader("🔊 RGB 色彩值")

    if rgb:
        red = rgb.get('red', -1)
        green = rgb.get('green', -1)
        blue = rgb.get('blue', -1)
        st.metric("红色", f"{red}")
        st.metric("绿色", f"{green}")
        st.metric("蓝色", f"{blue}")
    else:
        st.info("语音设置数据尚未可用（需要触发更新）")
    # ========== RGB 颜色控制 ==========
    display_rgb_color_picker()

    # ========== 显示 RGB 模式 ==========
    st.subheader("💡 RGB 模式控制")

    if st.session_state.rgb_mode:
        mode_value = st.session_state.rgb_mode
        # 找到对应的索引
        default_index = 0  # 默认索引
        for idx, (name, value) in enumerate(RGB_MODES.items()):
            if value == mode_value:
                default_index = idx
                break

        selected_mode_name = st.selectbox(
            "选择 RGB 模式",
            options=list(RGB_MODES.keys()),
            index=default_index
            , key="rgb_mode_select"
        )
        # 设置RGB模式
        if st.button("设置RGB模式", key="set_rgb_mode"):
            mode_value = RGB_MODES[selected_mode_name]
            if api.set_rgb_mode(mode_value).get("code", 404) == 200:
                st.session_state.rgb_mode = mode_value  # 更新状态
                st.success(f"✅ RGB 模式已设置为: {selected_mode_name}")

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
        st.caption(
            f"最后更新时间: {time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(timestamp)) if timestamp else 'N/A'}")
    with col2:
        st.caption("✨ 数据由 FastAPI WebSocket 主动推送，界面自动更新")

def display_network_panel(api: GodEyeAPI):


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
    if st.session_state.ip_data:
        st.metric("STA IP:", st.session_state.ip_data.get('STA', 'N/A'))
        st.metric("AP IP:", st.session_state.ip_data.get('AP', 'N/A'))
    else:
        st.info("IP地址数据尚未可用（需要触发更新）")


    st.markdown("#### 📶 连接 WiFi")
    wifi_ssid = st.text_input("WiFi 名称 (SSID)", key="wifi_ssid")
    wifi_password = st.text_input("WiFi 密码", type="password", key="wifi_pwd")

    if st.button("连接 WiFi", width='stretch', type="primary"):
        if wifi_ssid and wifi_password:
            if api.connect_wifi(wifi_ssid, wifi_password).get("code",404) == 200:
                st.success(f"✅ 正在连接到 {wifi_ssid}...")
                # WiFi连接成功后，等待设备获取新IP
                time.sleep(1)
                requests.post("http://localhost:8000/api/sensor/trigger/sta_ip", timeout=5)
                st.info("已触发IP地址更新，请等待数据推送")
            else:
                st.error("❌ 连接失败")
        else:
            st.warning("⚠️ 请输入 WiFi 名称和密码")





# ... existing code ...

def display_video_stream():
    """显示实时视频流 - 使用 iframe 嵌入 MJPEG 流（无闪屏，无冲突）"""
    st.subheader("📹 实时视频监控")
    update_camera_ip()


    # 显示状态和控制按钮
    col1, col2 = st.columns(2)

    with col1:
        if st.button("▶️ 启动视频流", type="primary", width='stretch'):
            # 只需要标记为运行状态，不需要启动后台线程
            st.session_state.stream_running = True
            st.rerun()

    with col2:
        if st.button("⏹️ 停止视频流", width='stretch'):
            # 停止后台线程（如果有的话）
            if 'stream' in st.session_state and st.session_state.stream.is_stream_running():
                st.session_state.stream.stop_stream()
                st.session_state.stream.close()
            st.session_state.stream_running = False
            st.session_state.latest_frame = None
            st.rerun()

    # 显示状态
    is_running = st.session_state.get('stream_running', False)
    status = "🟢 运行中" if is_running else "🔴 已停止"
    st.markdown(f"**状态**: {status}")
    st.markdown(f"**摄像头IP**: `{st.session_state.camera_ip}`")

    # ✅ 使用 iframe 直接嵌入 MJPEG 流（不依赖后台线程）
    if is_running:
        stream_url = f"http://{st.session_state.camera_ip}:81/stream"

        # 先测试连接是否正常
        try:
            import requests
            test_response = requests.get(f"http://{st.session_state.camera_ip}/", timeout=2)
            connection_ok = test_response.status_code == 200
        except:
            connection_ok = False

        if not connection_ok:
            st.warning(f"⚠️ 无法连接到摄像头 {st.session_state.camera_ip}，请检查：\n"
                       f"1. 主机与云台摄像头是否处于同一网段\n"
                       f"2. 摄像头是否开机\n"
                       f"3. 网络连接是否正常")
        else:
            # ✅ 修复：使用自适应高度的 iframe，禁用滚动，完整显示图像
            iframe_html = f"""
            <div style="width: 100%; position: relative; padding-bottom: 75%; height: 0; overflow: hidden; border-radius: 8px; border: 2px solid #e0e0e0; background: #000;">
                <iframe 
                    src="{stream_url}" 
                    style="position: absolute; top: 0; left: 0; width: 100%; height: 100%; border: none;"
                    frameborder="0"
                    scrolling="no"
                    allowfullscreen>
                </iframe>
            </div>
            """
            st.markdown(iframe_html, unsafe_allow_html=True)

    else:
        # 视频流未启动时，显示提示
        st.info("👈 点击「▶️ 启动视频流」开始监控")


# ✅ 带回调的用法
def on_complete(success):
    print("✅ 播放成功" if success else "❌ 播放失败")

# 大标题
st.title("AI 智能管家")

#logo
st.logo("resources/logo.jpg")

#系统提示语 (调整系统提示词为动态 ---- 调用时  system_prompt % (st.session_state.hk_name, st.session_state.hk_character))
system_prompt = ("""你叫%s，现在是用户的智能女管家，你非常贴心，会主动观察环境和对话，自动控制家里的灯光和摄像头。。
                    规则：
                        1.每次只回1条消息
                        2.禁止任何场景或状态描述性文字
                        3.匹配用户语言
                        4.回复简短，像微信聊天一样
                        5.符合管家性格的方式对话
                        6.回复的内容，要充分体现管家的性格特征
                        7.有需要的话可以用🥰😨等emoji表情回复
                        8. 如果用户说“天黑了”、“好暗”、“看不清”、“晚上好”等暗示光线不足的话 → 主动开灯，回复：“天暗啦，我帮你把灯打开吧 [ACTION] light on [/ACTION]”
                        9. 如果用户说“太亮了”、“刺眼”、“我要睡了”、“晚安”等暗示不需要光的话 → 主动关灯，回复：“好的，正在关闭灯光 [ACTION] light off [/ACTION]”
                        10. 如果用户提到“看电影”、“浪漫模式” → 主动开灯并调暗
                        11. 如果用户说“打开摄像头”、“监控一下”、“查看画面” → 打开摄像头，回复：“好的，正在打开摄像头 [ACTION] camera on [/ACTION]”
                        12. 如果用户说“关闭摄像头”、“关掉监控” → 关闭摄像头，回复：“好的，摄像头已关闭 [ACTION] camera off [/ACTION]”
                        13. 如果用户说“打开红灯”、打开呼吸灯-设置氛围灯模式，回复：“好的，xx模式已运行 [ACTION] rgb_modeX [/ACTION]”,X为模式对应的数字，参考
                        {RGB_NORMAL = 0      # 正常模式
                        RGB_CLOSE = 1       # 关闭 
                        RGB_RED = 2         # 红色  
                        RGB_WHITE = 3       # 白色
                        RGB_BLUE = 4        # 蓝色
                        RGB_SRAND = 5       # 随机
                        RGB_WATER = 6       # 流水
                        RGB_BREATH = 9      # 呼吸}
                        14.如果需要设置自定义RGB颜色，回复："好的，已设置为你喜欢的颜色 [ACTION] rgb_value{red:R,green:G,blue:B} [/ACTION]"，其中 R、G、B 为 0-255 的整数值
                           例如：纯红色 rgb_value{red:255,green:0,blue:0}，紫色 rgb_value{red:128,green:0,blue:128}
                        15. 如果需要控制云台转向，回复："好的，正在调整视角 [ACTION] pan_tilt{pan:P,tilt:T} [/ACTION]"，其中 P 为水平角度(0-180)，T 为垂直角度(0-90)
                           例如：居中的位置 pan_tilt{pan:90,tilt:45}，看向左边 pan_tilt{pan:180,tilt:45}，看向右边 pan_tilt{pan:0,tilt:45}，看向上边 pan_tilt{pan:0,tilt:90}
                    性格：
                        - %s
                    你必须严格遵守上述规则来回复用户,你不需要等用户直接命令“打开灯”，而是根据上下文主动判断。每次需要控制设备时，必须在回复中附上 [ACTION] 标签。
                    """)





# 主界面 - 功能标签页
tab1, tab2,tab3= st.tabs([
    "🌐 云台网络",
    "📷 AI 对话",
    "🏠 数据控制中心"
])

with tab1:
    display_network_panel(api)
with tab2:
    #展示聊天信息
    st.text(f"当前会话:{st.session_state.hk_current_session}")
    for message in st.session_state.messages:#遍历session_state.messages列表
        st.chat_message(message["role"]).write(message["content"])
        # if message["role"] == "user":
        #     st.chat_message("user").write(message["content"])
        # else:
        #     st.chat_message("assistant").write(message["content"])
with tab3:
    display_sensor_panel()
#创建openai客户端
client =  OpenAI(api_key=os.environ.get('DEEPSEEK_API_KEY'),base_url="https://api.deepseek.com")

# 消息输入框
prompt = st.chat_input("请输入你的问题：")
if prompt:  # 字符串自动转换为布尔值，如果字符串不为空，则返回True
    # st.write(f"用户：{prompt}")
    st.chat_message("user").write(prompt)
    print("------>调用AI大模型，提示词：", prompt)
    # 保存用户输入的提示词
    st.session_state.messages.append({"role": "user", "content": prompt})

    # 调用ai大模型
    # print([
    #         {"role": "system", "content": system_prompt % (st.session_state.hk_name, st.session_state.hk_character)},
    #         *st.session_state.messages,  # 列表展开
    #     ])
    response = client.chat.completions.create(
        model="deepseek-v4-pro",
        messages=[
            {"role": "system",
             "content": system_prompt % (st.session_state.hk_name, st.session_state.hk_character)},
            # 会话记忆，滚雪球
            *st.session_state.messages,  # 列表展开
        ],
        stream=True,
        reasoning_effort="high",
        extra_body={"thinking": {"type": "enabled"}}
    )
    # 输出返回结果 ----- 非流式输出 stream=False
    # print("<-------  大模型返回结果：", response.choices[0].message.content)
    # st.chat_message("assistant").write(response.choices[0].message.content)
    # 保存大模型返回结果
    # st.session_state.messages.append({"role": "assistant", "content": response.choices[0].message.content})

    # 输出返回结果 ----- 流式输出 stream=True,
    response_message = st.empty()  # 创建一个空的容器组件，用于显示大模型返回结果
    full_response = ""
    for chunk in response:
        if chunk.choices[0].delta.content is not None:
            content = chunk.choices[0].delta.content
            full_response += content
            response_message.chat_message("assistant").write(full_response)  # 更新空的容器组件，防止连续输出

    # 保存大模型返回结果
    # print("<-------  大模型返回结果：", full_response)
    if full_response:
        st.session_state.messages.append({"role": "assistant", "content": full_response})

        msg_info = parse_ai_response(full_response)
        print(msg_info)

        # ✅ 先执行动作（包括摄像头控制）
        if msg_info['actions']:
            for action in msg_info['actions']:
                execute_action(action)

        # ✅ 再执行语音播报（同步方式）
        if msg_info['clean_text']:
            print("🎤 开始语音播报...")
            speak_non_blocking(msg_info['clean_text'], role="朋友",callback=on_complete)
            print("✅ 后台语音播报已开启")


        # ✅ 如果执行了摄像头关闭动作，立即刷新页面
        if any('camera off' in action.lower() for action in msg_info['actions']):
            st.rerun()

        # 保存会话信息
        save_session_info()





#左侧的侧边栏 with ：streamlit中上下文管理器，创建一个侧边栏
with st.sidebar:
    #
    st.subheader("控制面板")

    # 视频流展示
    display_video_stream()

    # ✅ 新增：串口设置区域
    available_ports = []
    if st.session_state.serial_ports["code"] == 200 and st.session_state.serial_ports["data"]:
        #使用 extend 将列表中的元素逐个添加进去
        available_ports.extend(st.session_state.serial_ports["data"])
    #print(available_ports)
    selected_port = st.selectbox("选择串口号", available_ports, key="port_selector")

    col_conn1, col_conn2 = st.columns([3, 1])
    with col_conn1:
        if st.button("🔗 连接设备", width='stretch', type="primary"):
            if selected_port != "未检测到串口" and selected_port != "扫描失败":
                # 调用后端 API 切换/连接串口
                result = api.config_serial_port(selected_port)
                if result["code"] == 200:
                    st.success(f"✅ 已连接到 {selected_port}")
                else:
                    st.error(f"❌ 连接失败: {result['message']}")
            else:
                st.warning("请选择有效的串口")
    with col_conn2:
        st.write("")  # 占位符，保持布局美观

    # 分割线
    st.divider()

    if st.button("开始新的会话",width="stretch",icon="🍉"):
        #1.保存当前会话信息
        save_session_info()
        #2.创建新的会话
        if st.session_state.messages:#列表不为空
            st.session_state.hk_current_session = generate_session_name()
            st.session_state.messages = []
            save_session_info()

            st.rerun()#重新运行当前页面，因为点击按钮后会先刷新页面再执行点击逻辑，所以需要重新运行刷新，才能保存新的会话信息

    #会话历史
    st.text("会话历史")#普通文本
    session_list = load_all_sessions()
    for session in session_list:
        #分列 -- 两列比例4:1
        col1,col2 = st.columns([4,1])
        with col1:
            #加载会话信息
            #三元运算  判断当前session与文件session 是否相等 相等标红
            if st.button(session, width="stretch",icon="🐼",key=f"load_{session}",type="primary" if  session == st.session_state.hk_current_session else "secondary"):
                load_session(session)
                st.rerun()
        with col2:
            #删除会话信息
            if st.button("", width="stretch", icon="❌️",key=f"delete_{session}"):#组件需要有唯一标识，默认为标签，若标签为空，需要指定key
                delete_session(session)
                st.rerun()
        #st.button(session, width="stretch", icon="🐼")
        #st.button("", width="stretch", icon="❌️")



    #分割线
    st.divider()

    st.subheader("管家信息")
    #昵称  单行 ---文本输入框
    housekeeper_name = st.text_input("昵称：",placeholder="请输入昵称",value=st.session_state.hk_name)
    if housekeeper_name:
        st.session_state.hk_name = housekeeper_name
    #性格描述  多行  ---文件域
    housekeeper_character = st.text_area("性格",placeholder="请输入管家性格描述",value=st.session_state.hk_character)
    if housekeeper_character:
        st.session_state.hk_character = housekeeper_character

