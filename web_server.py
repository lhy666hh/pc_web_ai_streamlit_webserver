from typing import Any
import time
from fastapi import FastAPI,WebSocket, WebSocketDisconnect
from pydantic import BaseModel
from ble_modbus_rtu import MyModbus
from god_eye_master import GodEyeMaster
from home_rgb_master import HomeRGBMaster
import requests
import serial.tools.list_ports
import asyncio
import queue
import threading
import websockets
import json
from enum import Enum
from typing import Dict, Optional
import logging
#http://localhost:8000/docs 可访问调用自己写好的api接口
# ========== 传感器状态机定义 ==========
class SensorState(Enum):
    """传感器状态枚举"""
    IDLE = "idle"  # 空闲状态，未激活
    REQUESTING = "requesting"  # 请求中，等待设备响应
    READY = "ready"  # 就绪，数据可用
    ERROR = "error"  # 错误状态


class SensorConfig:
    """传感器配置类"""

    def __init__(self, name: str, update_interval: float, requires_trigger: bool = False,
                 data_func: Optional[callable] = None):
        self.name = name
        self.update_interval = update_interval  # 更新间隔（秒）
        self.requires_trigger = requires_trigger  # 是否需要外部触发
        self.state = SensorState.IDLE
        self.last_update_time = 0.0
        self.trigger_event = asyncio.Event()  # 用于事件驱动
        self.data_func = data_func  # 数据获取函数地址

# ========== 传感器数据采集器 ==========
class SensorDataCollector:
    """传感器数据采集器 - 实现状态机+时间轮询+事件驱动"""

    def __init__(self, god_eye_master: Optional[GodEyeMaster] = None,home_rgb_master: Optional[HomeRGBMaster] = None):
        self.god_eye = god_eye_master
        self.home_rgb = home_rgb_master
        self.sensor_configs: Dict[str, SensorConfig] = {}
        self._init_sensors()
        self._lock = asyncio.Lock()
        self.result = {
            "timestamp": time.time(),
            "god_eye_connected": False
        }
    def _init_sensors(self):
        """初始化传感器配置，绑定数据获取函数"""

        # 云台数据：高频更新，自动轮询
        self.sensor_configs["pan_tilt"] = SensorConfig(
            name="pan_tilt",
            update_interval=3.0,
            requires_trigger=False,
            data_func=self._get_pan_tilt_data
        )

        # 连接状态：中频更新
        self.sensor_configs["connection_status"] = SensorConfig(
            name="connection_status",
            update_interval=3.0,
            requires_trigger=True,
            data_func=self._get_connection_status
        )

        # IP地址：低频更新，需要触发
        self.sensor_configs["sta_ip"] = SensorConfig(
            name="ip_address",
            update_interval=10.0,
            requires_trigger=True,
            data_func=self._get_sta_ip
        )

        # AI模式：中频更新
        self.sensor_configs["ai_mode"] = SensorConfig(
            name="ai_mode",
            update_interval=20.0,
            requires_trigger=False,
            data_func=self._get_ai_mode
        )

        # 语音设置：低频更新，需要触发
        self.sensor_configs["vst"] = SensorConfig(
            name="vst",
            update_interval=8.0,
            requires_trigger=True,
            data_func=self._get_vst
        )

        # 二维码数据：极低频更新，需要触发
        self.sensor_configs["qr_data"] = SensorConfig(
            name="qr_data",
            update_interval=15.0,
            requires_trigger=True,
            data_func=self._get_qr_data
        )
        self.sensor_configs["rgb_data"] = SensorConfig(
            name="rgb_data",
            update_interval=15.0,
            requires_trigger=False,
            data_func=self._get_rgb
        )
        #temperature_rh
        self.sensor_configs["temperature_rh"] = SensorConfig(
            name="temperature_rh",
            update_interval=15.0,
            requires_trigger=False,
            data_func=self._get_temperature_rh
        )


    async def collect_all_sensors(self) -> dict:
        """采集所有传感器数据"""
        self.result["timestamp"]= time.time()

        # 检查设备连接状态
        if self.god_eye or self.home_rgb:
            device_ok = 2
            if self.god_eye:
                self.result["god_eye_connected"] = self.god_eye.is_connected()

            else:
                self.result["god_eye_connected"] = False
                device_ok -= 1
            if self.home_rgb:
                self.result["home_rgb_connected"] = self.home_rgb.is_connected()
            else:
                self.result["home_rgb_connected"] = False
                device_ok -= 1
            if device_ok <= 0:
                logging.error("设备未连接")
                return self.result
            # 并行采集各个传感器数据
            tasks = []
            for sensor_name, config in self.sensor_configs.items():
                if self._should_update(config):
                    tasks.append(self._collect_sensor_data(sensor_name))

            if tasks:
                sensor_results = await asyncio.gather(*tasks, return_exceptions=True)
                for sensor_result in sensor_results:
                    if isinstance(sensor_result, dict):
                        self.result.update(sensor_result)

        return self.result

    def _should_update(self, config: SensorConfig) -> bool:
        """判断是否应该更新传感器数据（时间轮询逻辑）"""
        current_time = time.time()

        # 如果需要触发且事件已设置，则更新
        if config.requires_trigger and config.trigger_event.is_set():
            config.trigger_event.clear()  # 清除事件标志
            config.last_update_time = current_time
            return True

        # 如果不需要触发，检查时间间隔
        if not config.requires_trigger:
            if current_time - config.last_update_time >= config.update_interval:
                config.last_update_time = current_time
                return True

        return False

    async def _collect_sensor_data(self, sensor_name: str) -> dict:
        """采集单个传感器数据（状态机逻辑 + 函数指针调用）"""
        config = self.sensor_configs.get(sensor_name)
        if not config or not config.data_func:
            logger.warning(f"传感器 {sensor_name} 未配置或无数据获取函数")
            return {}

        # 状态机：切换到请求中状态
        config.state = SensorState.REQUESTING

        try:
            # 调用绑定的数据获取函数
            result = await config.data_func()

            if result is not None:
                config.state = SensorState.READY
                config.data = result  # 缓存最新数据
                return result
            else:
                config.state = SensorState.ERROR
                return {}

        except Exception as e:
            logger.error(f"采集传感器 {sensor_name} 数据失败: {e}")
            config.state = SensorState.ERROR
            return {}

    def trigger_sensor(self, sensor_name: str):
        """触发特定传感器更新（外部调用接口）"""
        if sensor_name in self.sensor_configs:
            config = self.sensor_configs[sensor_name]
            if config.requires_trigger:
                config.trigger_event.set()
                logger.info(f"触发传感器数据获取: {sensor_name}")

    # ========== 传感器数据获取函数（解耦业务逻辑）==========

    async def _get_pan_tilt_data(self) -> dict:
        """获取云台数据"""
        if not self.god_eye:
            return {}
        pan_tilt_data = self.god_eye.get_current_pan_tilt()
        return pan_tilt_data if pan_tilt_data else {}


    async def _get_connection_status(self) -> dict:
        """获取连接状态"""
        if not self.god_eye:
            return {}
        status = self.god_eye.get_device_status()
        return {"device_status": status} if status else {}

    async def _get_sta_ip(self) -> dict:
        """获取IP地址"""
        if not self.god_eye:
            return {}
        ip_data = self.god_eye.get_sta_ip()
        return ip_data if ip_data else {}

    async def _get_ap_ip(self) -> dict:
        """获取IP地址"""
        if not self.god_eye:
            return {}
        ip_data = self.god_eye.get_ap_ip()
        return ip_data if ip_data else {}

    async def _get_ai_mode(self) -> dict:
        """获取AI模式"""
        if not self.god_eye:
            return {}
        ai_mode_data = self.god_eye.get_net_ai_mode()
        return {"ai_mode": ai_mode_data} if ai_mode_data else {}

    async def _get_vst(self) -> dict:
        """获取语音设置"""
        if not self.god_eye:
            return {}
        vst_data = self.god_eye.get_snr_vst()
        return {"vst": vst_data} if vst_data else {}

    async def _get_qr_data(self) -> dict:
        """获取二维码数据"""
        if not self.god_eye:
            return {}
        qr_data = self.god_eye.get_recognize_qr_data()
        return {"qr_data": qr_data} if qr_data else {}
    async def _get_rgb(self) -> dict:
        """获取RGB数据"""
        if not self.home_rgb:
            return {}
        rgb_data = self.home_rgb.get_rgb()
        return {"rgb": rgb_data} if rgb_data else {}
    async def _get_temperature_rh(self) -> dict:
        """获取RGB数据"""
        if not self.home_rgb:
            return {}
        rgb_data = self.home_rgb.get_temperature_rh()
        return {"temperature_rh": rgb_data} if rgb_data else {}

BLE_NAME = "PC_Master"
BLE_UUIDS  = "0000180000001000800000805f9b34fb"
BLE_UUIDN  = "00002a0100001000800000805f9b34fb"
BLE_UUIDW  = "00002a0000001000800000805f9b34fb"
SERIAL_PORT = 'COM4'
BAUD_RATE = 115200

slave_god_eye: GodEyeMaster
slave_home_rgb: HomeRGBMaster
# 定义全局传感器采集器
global_collector: Optional[SensorDataCollector] = None

def scan_available_ports():
    """
    扫描并返回所有可用的串口信息
    Returns:
        list: 包含串口设备路径的列表，如 ['COM3', 'COM4'] (Windows) 或 ['/dev/ttyUSB0'] (Linux/Mac)
    """
    ports = serial.tools.list_ports.comports()
    available_ports = []

    for port in ports:
        # port.device 是串口号 (如 COM3)
        # port.description 是设备描述 (如 USB-SERIAL CH340)
        # port.hwid 是硬件ID
        available_ports.append(port.device)

    return available_ports

def modbus_config(serial_port: str = SERIAL_PORT):
    global slave_god_eye, global_collector, slave_home_rgb
    slave_god_eye = None
    slave_home_rgb = None
    # 创建配置对象
    my_modbus = MyModbus(serial_port, BAUD_RATE)
    config_ok = False
    # 连接串口
    if not my_modbus.connect():
        print(f"无法连接到串口: {serial_port}")
        return  config_ok
    else:
        my_modbus.disconnect()

    try:
        # 1. 测试连接
        if not my_modbus.device_config(BLE_NAME, BLE_UUIDS, BLE_UUIDN, BLE_UUIDW):
            print("\n请检查:")
            print("  1. 串口号是否正确")
            print("  2. 蓝牙模块是否已连接")
            print("  3. 波特率是否匹配（尝试修改 baudrate 参数）")
        else:
            if my_modbus.slaves_scan([2,3]):
                if 3 in my_modbus.get_slave_ids():
                    slave_god_eye = GodEyeMaster(my_modbus, "god eye", 3)


                if 2 in my_modbus.get_slave_ids():
                    slave_home_rgb = HomeRGBMaster(my_modbus, "home rgb", 2)

                # 每次重新配置设备时，更新全局采集器的设备引用
                if global_collector is None:
                    global_collector = SensorDataCollector(slave_god_eye,slave_home_rgb)
                else:
                    global_collector.home_rgb = slave_home_rgb
                    global_collector.god_eye = slave_god_eye
                config_ok = True

    except Exception as e:
        print(f"Error: {str(e)}")
    finally:
        return config_ok





#数据模型----将返回数据序列化为JSON格式
class ApiResponse(BaseModel):
    code: int
    message: str
    data: Any #任意类型
#
class ChatRequest(BaseModel):
    command: dict

"""
#
class ChatRequest(BaseModel):
    session_id: str
    message: str
    
#交互
@app.post("/api/chat")
def chat(request: ChatRequest):
    print(f"与ai交互{request.session_id}:{request.message}")
    return ApiResponse(code=200,message="success",data="ai返回数据")

"""

# ... existing code ...



# 配置日志
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)
"""
查询：get   删除：delete  新增：post  修改：put
"""
# 创建fastapi实例
app = FastAPI(title="智能管家后端")

#websocket 服务
# ---------- 全局 WebSocket 管理（使用队列实现线程安全）----------
class WebSocketManager:
    def __init__(self):
        self.latest_data = {"pan": 0.0, "tilt": 0.0}
        self.running = False
        self.thread = None
        self.loop = None
        self.data_queue = queue.Queue()

    def start(self, uri="ws://localhost:8000/ws/sensor"):
        if self.running:
            return
        self.running = True
        self.thread = threading.Thread(target=self._run_async_client, args=(uri,), daemon=True)
        self.thread.start()

    def _run_async_client(self, uri):
        self.loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self.loop)
        self.loop.run_until_complete(self._listen(uri))

    async def _listen(self, uri):
        try:
            async with websockets.connect(uri) as ws:
                while self.running:
                    try:
                        message = await ws.recv()
                        data = json.loads(message)
                        # 通过队列传递数据到主线程（线程安全）
                        self.data_queue.put(data)
                    except websockets.exceptions.ConnectionClosed:
                        break
        except Exception as e:
            print(f"WebSocket error: {e}")

    def get_latest_data(self):
        """从队列中获取最新数据（在主线程中调用，线程安全）"""
        try:
            # 获取所有待处理的数据，只保留最新的
            while not self.data_queue.empty():
                self.latest_data = self.data_queue.get_nowait()
        except queue.Empty:
            pass
        return self.latest_data





# ========== 传感器数据采集器 ==========


@app.websocket("/ws/sensor")
async def sensor_data_ws(websocket: WebSocket):
    await websocket.accept()
    print("Streamlit client connected")

    # 确保全局采集器已初始化
    global global_collector
    if global_collector is None and slave_god_eye:
        global_collector = SensorDataCollector(slave_god_eye)

    collector = global_collector

    if not collector:
        await websocket.send_json({"error": "Collector not initialized"})
        return

    try:
        while True:
            # 采集所有传感器数据
            data = await collector.collect_all_sensors()

            # 发送数据给客户端
            await websocket.send_json(data)

            # 动态调整推送间隔
            sleep_time = 2.0  # 默认休眠时间

            if collector.sensor_configs:
                # 找出所有不需要触发（自动轮询）的传感器的最小更新间隔
                auto_intervals = [
                    config.update_interval
                    for config in collector.sensor_configs.values()
                    if not config.requires_trigger
                ]

                if auto_intervals:
                    min_interval = min(auto_intervals)
                    sleep_time = min(min_interval, 2.0)
                # 如果全是需触发的传感器，则使用默认休眠时间或根据业务需求调整

            await asyncio.sleep(sleep_time)

    except WebSocketDisconnect:
        print("Client disconnected")
    except Exception as e:
        print(f"WebSocket error: {e}")


@app.post("/api/sensor/trigger/{sensor_name}")
def trigger_sensor_update(sensor_name: str):
    """触发特定传感器的立即更新（事件驱动）"""
    global global_collector

    if not global_collector:
        return ApiResponse(code=500, message="采集器未初始化", data=None)

    # 直接使用全局采集器触发事件，这样 WebSocket 里的任务就能收到信号了
    global_collector.trigger_sensor(sensor_name)

    return ApiResponse(
        code=200,
        message=f"已触发传感器 {sensor_name} 更新",
        data={"sensor": sensor_name, "triggered": True}
    )

@app.get("/api/sensor/status")
def get_sensor_status():
    """获取所有传感器的当前状态"""
    global slave_god_eye

    if not slave_god_eye:
        return ApiResponse(code=500, message="设备未连接", data=None)

    collector = SensorDataCollector(slave_god_eye)
    status = {}

    for name, config in collector.sensor_configs.items():
        status[name] = {
            "state": config.state.value,
            "update_interval": config.update_interval,
            "requires_trigger": config.requires_trigger,
            "last_update": config.last_update_time
        }

    return ApiResponse(code=200, message="success", data=status)


# @app.get("/api/sensor/data")
# def get_sensor_data():
#     """获取当前最新的传感器数据"""
#     global slave_god_eye
#
#     if not slave_god_eye:
#         return ApiResponse(code=500, message="设备未连接", data=None)
#
#     collector = SensorDataCollector(slave_god_eye)
#     # 这里可以返回缓存的最新数据
#     return ApiResponse(code=200, message="success", data={})

"""对于需要外部触发的传感器，可以通过以下API触发：
POST /api/sensor/trigger/ip_address
  POST /api/sensor/trigger/voice_settings  
  POST /api/sensor/trigger/qr_data
  // demo:连接WebSocket
const ws = new WebSocket('ws://localhost:8000/ws/sensor');

ws.onmessage = (event) => {
    const data = JSON.parse(event.data);
    console.log('收到传感器数据:', data);
};

// 触发特定传感器更新
fetch('http://localhost:8000/api/sensor/trigger/ip_address', {
    method: 'POST'
});
  """
##########################################################

#挂载静态资源的文件目录。
#app.mount("static",StaticFiles(directory="static"), name="static" )
#定义api接口---》该函数返回值表示接口的返回值


@app.get("/api/serial_ports")
def get_serial_ports():
    available_ports = scan_available_ports()
    return ApiResponse(code=200,message="success",data=available_ports)


@app.get("/api/god_eye/ip")
def get_ip():
    data = []
    # 确保全局采集器已初始化
    global global_collector
    if not global_collector:
        return ApiResponse(code=500,message="设备未连接",data=[])
    else:
        sta_ip = global_collector.result.get('sta_ip', '0.0.0.0')
        ap_ip = "192.168.4.1"
        data.append({'id':0,'ip':sta_ip})
        data.append({'id': 1, 'ip': ap_ip})
        return ApiResponse(code=200,message="success",data=data)

@app.put("/api/god_eye/ip")
def update_ip(request: ChatRequest):
    # 触发STA IP更新
    requests.post("http://localhost:8000/api/sensor/trigger/sta_ip", timeout=3)
    return ApiResponse(code=200,message="update_ip ok",data=[])


@app.get("/api/god_eye/snr_vst")
def get_snr_vst():
    data = []
    # 确保全局采集器已初始化
    global global_collector
    if not global_collector:
        return ApiResponse(code=500, message="设备未连接", data=[])
    else:
        vst_data = global_collector.result.get('vst', {"voice":-1, "speed":-1, "tone":-1})
        data.append(vst_data)
        return ApiResponse(code=200, message="success", data=data)

@app.put("/api/god_eye/snr_vst")
def set_snr_vst(request: ChatRequest):
    if slave_god_eye:
        slave_god_eye.set_vst(request.command["voice"], request.command["speed"], request.command["tone"])
    return ApiResponse(code=200,message="set_snr_vst ok",data=[])

@app.post("/api/god_eye/snr_play")
def play_text_audio(request: ChatRequest):
    if slave_god_eye:
        slave_god_eye.speaker_play(request.command["text"])
    return ApiResponse(code=200,message="play_text_audio ok",data=[])

@app.get("/api/god_eye/qr_data")
def get_qr_data():
    data = ""
    data = []
    # 确保全局采集器已初始化
    global global_collector
    if not global_collector:
        return ApiResponse(code=500, message="设备未连接", data=[])
    else:
        qr_data = global_collector.result.get('qr_data', '')
        data.append(qr_data)
        return ApiResponse(code=200, message="success", data=data)

@app.get("/api/god_eye/pan_tilt")
def get_pan_tilt():
    data = []
    global global_collector
    if not global_collector:
        return ApiResponse(code=500, message="设备未连接", data=[])
    else:
        pan = global_collector.result.get('pan', 0.0)
        tilt = global_collector.result.get('tilt', 0.0)
        data.append({"pan":pan, "tilt":tilt})
        return ApiResponse(code=200, message="success", data=data)

@app.put("/api/serial_port")
def set_serial_port(request: ChatRequest):
    port = request.command["serial_port"]
    if modbus_config(port):
        return ApiResponse(code=200,message="set serial_port ok",data=[])
    else :
        return ApiResponse(code=500,message="set serial_port error",data=[])


@app.put("/api/god_eye/pan_tilt")
def set_pan_tilt(request: ChatRequest):
    if slave_god_eye:
        # 确保转换为浮点数，后端会再乘以10转换为整数
        pan = float(request.command["pan"])
        tilt = float(request.command["tilt"])
        slave_god_eye.set_servo_pan_tilt(pan, tilt)
    return ApiResponse(code=200,message="set pan_tilt ok",data=[])

@app.get("/api/god_eye/ai_mode")
def get_ai_mode():
    data = []
    global global_collector
    if not global_collector:
        return ApiResponse(code=500, message="设备未连接", data=[])
    else:
        ai_mode = global_collector.result.get('ai_mode', {})
        data.append(ai_mode)
        return ApiResponse(code=200, message="success", data=data)


@app.put("/api/god_eye/ai_mode")
def set_ai_mode(request: ChatRequest):
    if slave_god_eye:
        slave_god_eye.set_ai_mode(request.command["ai_mode"])
    return ApiResponse(code=200,message="set ai_mode ok",data=[])

@app.put("/api/god_eye/wifi")
def connect_wifi(request: ChatRequest):
    if slave_god_eye:
        print(request.command["ssid"], request.command["password"])
        slave_god_eye.join_ap(request.command["ssid"], request.command["password"])
    return ApiResponse(code=200,message="connect_wifi ok",data=[])


@app.put("/api/home_rgb/rgb_mode")
def set_rgb_mode(request: ChatRequest):
    if slave_home_rgb:
        slave_home_rgb.set_rgb_mode(request.command["rgb_mode"])
        return ApiResponse(code=200,message="success",data=[])
    else:
        return ApiResponse(code=500,message="error",data=[])

@app.put("/api/home_rgb/rgb")
def set_rgb(request: ChatRequest):
    if slave_home_rgb:
        slave_home_rgb.set_rgb(request.command["red"], request.command["green"], request.command["blue"])
        return ApiResponse(code=200,message="success",data=[])
    else:
        return ApiResponse(code=500,message="error",data=[])

# ==================== API 调用封装 ====================
class GodEyeAPI:
    """God Eye API 调用封装类"""
    def __init__(self, base_url: str = "http://localhost:8000"):
        self.base_url = base_url
        # 添加缓存机制
        self._cache = {}
        self._cache_timestamps = {}
        self._cache_ttl = 2  # 缓存有效期（秒）

    def _get_cached_data(self, key: str):
        """获取缓存数据，如果过期则返回None"""
        import time
        if key in self._cache and key in self._cache_timestamps:
            if time.time() - self._cache_timestamps[key] < self._cache_ttl:
                return self._cache[key]
        return None

    def _set_cached_data(self, key: str, data: dict):
        """设置缓存数据"""
        import time
        self._cache[key] = data
        self._cache_timestamps[key] = time.time()

    def _make_request(self, method: str, endpoint: str, data: dict = None, use_cache: bool = False) -> dict:
        """通用请求方法"""
        # 对于GET请求，尝试使用缓存
        cache_key = f"{method}:{endpoint}" if use_cache else None
        if method.upper() == "GET" and use_cache and cache_key:
            cached = self._get_cached_data(cache_key)
            if cached is not None:
                return cached

        url = f"{self.base_url}{endpoint}"
        try:
            if method.upper() == "GET":
                response = requests.get(url, timeout=5)
            elif method.upper() == "PUT":
                response = requests.put(url, json={"command": data}, timeout=5)
            elif method.upper() == "POST":
                response = requests.post(url, json={"command": data}, timeout=5)
            else:
                raise ValueError(f"不支持的请求方法: {method}")

            response.raise_for_status()
            result = response.json()

            # 缓存GET请求的结果
            if method.upper() == "GET" and use_cache and cache_key:
                self._set_cached_data(cache_key, result)

            return result
        except requests.exceptions.RequestException as e:
            #st.error(f"API 请求失败: {str(e)}")
            return {"code": 500, "message": str(e), "data": None}

    # --- IP 地址相关 ---
    def get_ip_addresses(self, use_cache: bool = True) -> dict:
        """获取 STA 和 AP IP 地址"""
        return self._make_request("GET", "/api/god_eye/ip", use_cache=use_cache)

    def update_ip(self, sta_or_ap: int) -> dict:
        """更新 IP 地址 (0=STA, 1=AP)"""
        result = self._make_request("PUT", "/api/god_eye/ip", {"sta_or_ap": sta_or_ap})

        # 清除IP缓存
        self._cache.pop("GET:/api/god_eye/ip", None)
        return result

    # --- 语音设置相关 ---
    def get_voice_settings(self, use_cache: bool = True) -> dict:
        """获取语音音色/速度/语调设置"""
        return self._make_request("GET", "/api/god_eye/snr_vst", use_cache=use_cache)

    def set_voice_settings(self, voice: int, speed: int, tone: int) -> dict:
        """设置语音音色/速度/语调"""
        # 确保传递的是整数类型
        result = self._make_request("PUT", "/api/god_eye/snr_vst",
                                    {"voice": int(voice), "speed": int(speed), "tone": int(tone)})
        # 清除语音设置缓存
        self._cache.pop("GET:/api/god_eye/snr_vst", None)
        return result

    def play_text_audio(self, text: str) -> dict:
        """播放文本转语音"""
        return self._make_request("POST", "/api/god_eye/snr_play", {"text": text})

    # # --- 云台控制相关 ---
    def get_pan_tilt(self, use_cache: bool = True) -> dict:
        """获取当前云台角度"""
        return self._make_request("GET", "/api/god_eye/pan_tilt", use_cache=use_cache)

    def set_pan_tilt(self, pan: float, tilt: float) -> dict:
        """设置云台角度 (pan: 水平, tilt: 垂直)"""
        # 确保传递的是数值类型
        result = self._make_request("PUT", "/api/god_eye/pan_tilt",
                                    {"pan": float(pan), "tilt": float(tilt)})
        # 清除云台位置缓存
        self._cache.pop("GET:/api/god_eye/pan_tilt", None)
        return result

    # --- AI 模式相关 ---
    def get_ai_mode(self, use_cache: bool = True) -> dict:
        """获取当前 AI 模式"""
        return self._make_request("GET", "/api/god_eye/ai_mode", use_cache=use_cache)

    def set_ai_mode(self, ai_mode: int) -> dict:
        """设置 AI 模式"""
        # 确保传递的是整数类型
        result = self._make_request("PUT", "/api/god_eye/ai_mode", {"ai_mode": int(ai_mode)})
        # 清除AI模式缓存
        self._cache.pop("GET:/api/god_eye/ai_mode", None)
        return result

    #--- 二维码识别 ---
    def get_qr_data(self) -> dict:
        """获取二维码识别数据"""
        return self._make_request("GET", "/api/god_eye/qr_data")

    # --- WiFi 连接 ---
    def connect_wifi(self, ssid: str, password: str) -> dict:
        """连接到 WiFi"""
        return self._make_request("PUT", "/api/god_eye/wifi",
                                  {"ssid": ssid, "password": password})
    #获取串口列表
    def get_serial_ports(self,use_cache: bool = True) -> dict:
        return self._make_request("GET", "/api/serial_ports",use_cache=use_cache)

    # 串口配置
    def config_serial_port(self, serial_port: str) -> dict:
        """配置串口"""
        return self._make_request("PUT", "/api/serial_port",
                                  {"serial_port": serial_port})

    def set_rgb_mode(self, rgb_mode:int) -> dict:
        """设置语音音色/速度/语调"""
        # 确保传递的是整数类型
        result = self._make_request("PUT", "/api/home_rgb/rgb_mode",
                                    {"rgb_mode":int(rgb_mode)})
        return result



#启动服务--->uvicorn python中轻量级的web服务器
if __name__ == '__main__':
    ports = scan_available_ports()
    if ports:
        print("检测到以下可用串口:")
        for p in ports:
            print(f" - {p}")
    else:
        print("未检测到任何可用串口")

    if modbus_config(SERIAL_PORT):
        print("modbus配置成功")
    else:
        print("modbus配置失败")
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8004)