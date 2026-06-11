from ble_modbus_rtu import MyModbus
from enum import IntEnum
class Reg26RecType(IntEnum):
    """
    寄存器26记录类型枚举（对应C语言的REG26_REC_TYPE）
    """
    # MODBUS_HID_K_NORMAL = 0  # 正常模式
    # MODBUS_HID_K_NORMAL_STR_SET = 1  # 正常字符串设置
    # MODBUS_HID_K_COMBO_SET = 2  # 组合设置
    # MODBUS_HID_K_ONE_NORMAL_SET = 3  # 单次正常设置
    # MODBUS_HID_K_BUFFER_SET = 4  # 缓冲区设置
    MODBUS_AIESP_SET_AI_MODE = 16  # 设置AI模式
    MODBUS_AIESP_JOIN_AP = 17  # 加入AP
    MODBUS_AIESP_GET_IP = 18  # 获取IP
    MODBUS_AIESP_SET_SERVO_PAN_TILT = 19  # 设置舵机云台
    MODBUS_AIESP_SPEAKER = 20  # 扬声器控制
    MODBUS_AIESP_SET_VST = 21  # 设置VST
class RegMap(IntEnum):
    """
    寄存器映射枚举（对应C语言的REG_MAP_E）
    """
    REG_WIFI_NET_AI_MODE = 6  # AI模式寄存器
    REG_STA_IP_MSB_2BYTE = 7  # STA IP高2字节
    REG_STA_IP_LSB_2BYTE = 8  # STA IP低2字节
    REG_AP_IP_MSB_2BYTE = 9   # AP IP高2字节
    REG_AP_IP_LSB_2BYTE = 10  # AP IP低2字节
    REG_CURRENT_PAN = 11       # 目标水平角度
    REG_CURRENT_TILT = 12      # 目标垂直角度
    REG_RECOGNIZE_FACE_ID = 13  # 识别人脸ID
    REG_RECOGNIZE_QR_DATA = 14  # 识别二维码数据
    REG_SNR_VST = 15          # 语音音色/速度/语调

class AIMode(IntEnum):
    """
    AI模式枚举（对应C语言的AI_mode_t）
    """
    Normal_AI = 0        # 不检测 No detection
    Cat_Dog_AI = 1       # 猫狗检测 Cat and Dog Detection
    FACE_AI = 2          # 人脸检测 Face Detection
    COLOR_AI = 3         # 颜色检测 Color Detection
    REFACE_AI = 4        # 人脸识别 Face Recognition
    QR_AI = 5            # 二维码识别 QR code recognition


class GodEyeMaster:
    def __init__(self, modbus_rtu: MyModbus,slave_name,slave_address):
        self.modbus_rtu = modbus_rtu
        self.name = slave_name
        self.address = slave_address
        self.connect_sta = True
        pass
    def is_connected(self):
        # 获取出错次数
        error_cnt = self.modbus_rtu.get_error_count(self.address)

        # 判断蓝牙是否连接（出错次数 >= 0 表示从机在列表中,-1:不在列表中，》0通讯失败次数：从机未响应或主机蓝牙模块异常）
        if (error_cnt >= 0) and (error_cnt < 3):
            self.connect_sta = True
        else:
            self.connect_sta = False
        return self.connect_sta
    def get_error_count(self):
        return self.modbus_rtu.get_error_count(self.address)
    def get_device_status(self):
        """
        获取从机设备连接状态和串口状态

        Returns:
            dict: 包含设备和串口状态信息的字典
                - ble_connected: bool, 蓝牙是否已连接（基于 slave_address）
                - slave_address: int, 从机地址
                - slave_name: str, 从机名称
                - error_cnt: int, 通信出错次数
        """
        # 获取出错次数
        error_cnt = self.modbus_rtu.get_error_count(self.address)

        # 判断蓝牙是否连接（出错次数 >= 0 表示从机在列表中,-1:不在列表中，》0通讯失败次数：从机未响应或主机蓝牙模块异常）
        if (error_cnt >= 0) and (error_cnt < 3):
            self.connect_sta = True
        else:
            self.connect_sta = False

        status = {
            "connected": self.connect_sta,
            "slave_address": self.address,
            "slave_name": self.name,
            "error_cnt": error_cnt
        }

        return status

    #命令控制函数
    def set_ai_mode(self,mode:AIMode):
        data = [Reg26RecType.MODBUS_AIESP_SET_AI_MODE, mode]
        self.modbus_rtu.write_multple_registers(self.address,26, data)
    def set_vst(self,voice, speed,tone):
        data = [Reg26RecType.MODBUS_AIESP_SET_VST, voice, speed, tone]
        self.modbus_rtu.write_multple_registers(self.address,26, data)
    def set_servo_pan_tilt(self,pan,tilt):
        data = [Reg26RecType.MODBUS_AIESP_SET_SERVO_PAN_TILT, (int)(pan*10), (int)(tilt*10)]
        self.modbus_rtu.write_multple_registers(self.address,26, data)
    def speaker_play(self,audio_string):
        self.modbus_rtu.write_slave_string(self.address, 30, audio_string)
        self.modbus_rtu.write_hold_register(self.address, 26, Reg26RecType.MODBUS_AIESP_SPEAKER)

    def update_ip(self,sta_or_ap):
        if sta_or_ap == 0:
            self.modbus_rtu.write_multple_registers(self.address,26, [Reg26RecType.MODBUS_AIESP_GET_IP, 0])
        else:
            self.modbus_rtu.write_multple_registers(self.address,26, [Reg26RecType.MODBUS_AIESP_GET_IP, 1])
    def join_ap(self,ssid,password):
        temp_str = ssid +" "+ password
        self.modbus_rtu.write_slave_string(self.address, 30, temp_str)
        self.modbus_rtu.write_hold_register(self.address, 26, Reg26RecType.MODBUS_AIESP_JOIN_AP)
        #print(temp_str)
    #寄存器数据读取函数

    def get_ip(self,sta_or_ap):
        ip = {"id":0, "ip":"0.0.0.0"}
        if sta_or_ap == 0:
            data =self.modbus_rtu.get_hold_register(self.address,RegMap.REG_STA_IP_MSB_2BYTE, 2)
        else:
            data =self.modbus_rtu.get_hold_register(self.address,RegMap.REG_AP_IP_MSB_2BYTE, 2)
        if data and len(data) == 2:
            ip["id"] = 0 if sta_or_ap == 0 else 1
            ip["ip"] = str(data[0]>>8)+"."+str(data[0]&0x00ff)+"."+str(data[1]>>8)+"."+str(data[1]&0x00ff)
            # ip.append(data[0]>>8)
            # ip.append(data[0]&0x00ff)
            # ip.append(data[1]>>8)
            # ip.append(data[1]&0x00ff)
        return ip
    def get_sta_ip(self):
        self.update_ip(0)
        ip = {"sta_ip":"0.0.0.0"}
        data =self.modbus_rtu.get_hold_register(self.address,RegMap.REG_STA_IP_MSB_2BYTE, 2)
        if data and len(data) == 2:
            ip["sta_ip"] = str(data[0]>>8)+"."+str(data[0]&0x00ff)+"."+str(data[1]>>8)+"."+str(data[1]&0x00ff)
        return ip
    def get_ap_ip(self):
        ip = {"ap_ip":"0.0.0.0"}
        data =self.modbus_rtu.get_hold_register(self.address,RegMap.REG_AP_IP_MSB_2BYTE, 2)
        if data and len(data) == 2:
            ip["ap_ip"] = str(data[0]>>8)+"."+str(data[0]&0x00ff)+"."+str(data[1]>>8)+"."+str(data[1]&0x00ff)
    def get_net_ai_mode(self):
        data = self.modbus_rtu.get_hold_register(self.address,RegMap.REG_WIFI_NET_AI_MODE, 1)
        if data:
            return {"net":data[0]>>8, "mode":data[0]&0x00ff}
            #return [data[0]>>8,data[0]&0x00ff]
        else:
            return {"net":-1, "mode":0}
    def get_recognize_qr_data(self):
        data = self.modbus_rtu.get_hold_register(self.address,RegMap.REG_RECOGNIZE_QR_DATA, 1)
        if data:
            return self.modbus_rtu.read_slave_string(self.address, 60,15)
        else:
            return ""
    def get_recognize_face_id(self):
        data = self.modbus_rtu.get_hold_register(self.address,RegMap.REG_RECOGNIZE_FACE_ID, 1)
        if data:
            return data[0]
        else:
            return []
    def get_current_pan_tilt(self):

        data = self.modbus_rtu.get_hold_register(self.address,RegMap.REG_CURRENT_PAN, 2)
        if data and len(data) == 2:
            return {"pan":data[0]/10.0, "tilt":data[1]/10.0}
        return {"pan":-1, "tilt":-1}

    def get_snr_vst(self):
        data = self.modbus_rtu.get_hold_register(self.address,RegMap.REG_SNR_VST, 1)
        vst = {"voice":-1, "speed":-1, "tone":-1}
        if data:
            vst["voice"] = data[0]>>8
            vst["speed"] = (data[0]&0x00f0)>>4
            vst["tone"] = data[0]&0x000f
        return vst










