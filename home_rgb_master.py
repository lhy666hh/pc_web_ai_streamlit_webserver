from ble_modbus_rtu import MyModbus
from enum import IntEnum
class Reg26RecType(IntEnum):
    """
    寄存器26记录类型枚举（对应C语言的REG26_REC_TYPE）
    """
    MODBUS_HID_K_NORMAL = 0  # 正常模式
    MODBUS_HID_K_NORMAL_STR_SET = 1  # 正常字符串设置
    MODBUS_HID_K_COMBO_SET = 2  # 组合设置
    MODBUS_HID_K_ONE_NORMAL_SET = 3  # 单次正常设置
    MODBUS_HID_K_BUFFER_SET = 4  # 缓冲区设置

class RegMap(IntEnum):
    TEMPERATURE = 6
    RH = 7
    REG_RED = 8  # AI模式寄存器
    RGB_GREEN = 9
    REG_BLUE = 10
class WS2812Mode(IntEnum):
    """
    WS2812 LED模式枚举（对应C语言的WS2812_MODE）
    """
    RGB_NORMAL = 0      # 正常模式
    RGB_CLOSE = 1       # 关闭
    RGB_RED = 2         # 红色
    RGB_WHITE = 3       # 白色
    RGB_BLUE = 4        # 蓝色
    RGB_SRAND = 5       # 随机
    RGB_WATER = 6       # 流水
    RGB_HIGH_LIGHT = 7  # 高亮
    RGB_LOW_LIGHT = 8   # 低亮
    RGB_BREATH = 9      # 呼吸


class HomeRGBMaster:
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
    def set_rgb_mode(self,mode:WS2812Mode):
        if mode < 0 or mode > 10:
            return
        data = [Reg26RecType.MODBUS_HID_K_NORMAL_STR_SET, 0,0,0,mode+48]
        self.modbus_rtu.write_multple_registers(self.address,26, data)
    def set_rgb(self,red,green,blue):
        if red < 0 or red > 255 or green < 0 or green > 255 or blue < 0 or blue > 255:
            return
        data = [Reg26RecType.MODBUS_HID_K_NORMAL_STR_SET, 0,0,0, (ord('0') << 8) | ord('1'),(red<<8),(green<<8),(blue<<8)]
        self.modbus_rtu.write_multple_registers(self.address,26, data)

    def get_temperature_rh(self):
        temp = {"temperature":-1, "rh":-1}
        data =self.modbus_rtu.get_hold_register(self.address,RegMap.TEMPERATURE, 2)
        if data and len(data) == 2:
            temp["temperature"] = data[0]
            temp["rh"] = data[1]
        return temp

    def get_rgb(self):
        rgb = {"red":-1, "green":-1, "blue":-1}
        data =self.modbus_rtu.get_hold_register(self.address,RegMap.REG_RED, 3)
        if data and len(data) == 3:
            rgb["red"] = data[0]
            rgb["green"] = data[1]
            rgb["blue"] = data[2]
        return rgb











