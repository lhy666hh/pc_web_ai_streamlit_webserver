import modbus_tk.modbus_rtu as modbus_rtu
import serial
import modbus_tk.defines as cst
from typing import Tuple, List
import time





class BluetoothATConfig:
    """蓝牙AT指令配置类"""

    def __init__(self, port='COM11', baudrate=115200, timeout=2):
        self.sn = "000001"
        self.id = "0001"
        self.port = port
        self.baudrate = baudrate
        self.timeout = timeout
        self.ser = None
        self.config_ok = False

    def connect(self):
        """打开串口连接"""
        try:
            self.ser = serial.Serial(
                port=self.port,
                baudrate=self.baudrate,
                bytesize=8,
                parity='N',
                stopbits=1,
                timeout=self.timeout
            )
            if self.ser.is_open:
                print(f"✓ 串口 {self.port} 已打开")
                return True
            else:
                print(f"✗ 串口 {self.port} 打开失败")
                return False
        except Exception as e:
            print(f"✗ 打开串口失败: {str(e)}")
            return False

    def disconnect(self):
        """关闭串口连接"""
        if self.ser and self.ser.is_open:
            self.ser.close()
            #print(f"✓ 串口 {self.port} 已关闭")

    def send_at_command(self, command, wait_time=0.5):
        if not self.ser or not self.ser.is_open:
            print("✗ 串口未打开")
            return None

        try:
            # 清空输入输出缓冲区
            self.ser.reset_input_buffer()
            self.ser.reset_output_buffer()

            # 发送AT指令（添加回车换行）
            full_command = f"{command}\r\n"
            self.ser.write(full_command.encode('utf-8'))
            #print(f"→ 发送: {command}")

            # 等待响应
            time.sleep(wait_time)

            # 读取响应
            response = b""
            while self.ser.in_waiting > 0:
                response += self.ser.read(self.ser.in_waiting)
                time.sleep(0.01)

            response_str = response.decode('utf-8', errors='ignore').strip()
            # if response_str:
            #     print(f"← 响应: {response_str}")

            return response_str
        except Exception as e:
            print(f"✗ 发送指令失败: {str(e)}")
            return None

    def device_config(self, ble_name, ble_uuids, ble_uuidn, ble_uuidw):
        """测试蓝牙模块连接"""
        if not self.connect():
            return False
        print("\n=== 测试蓝牙模块连接 ===")
        response = self.send_at_command("AT+REBOOT=1", wait_time=1)
        if response and "OK" in response.upper():
            print("✓ 蓝牙模块连接正常")
            self.__set_device_name(ble_name)
            self.__set_device_uuids(ble_uuids)
            self.__set_device_uuidn(ble_uuidn)
            self.__set_device_uuidw(ble_uuidw)
            self.__set_device_mac("000001000001")
            self.config_ok = True
        else:
            print("✗ 蓝牙模块无响应")
            self.config_ok = False
        self.disconnect()
        return self.config_ok
    def __set_device_name(self, name):
        """设置蓝牙设备名称"""
        #print(f"\n=== 设置蓝牙设备名称: {name} ===")
        response = self.send_at_command(f"AT+NAME={name}")
        if response and "OK" in response.upper():
            print("✓ 蓝牙设备名称设置成功")
            return True
        else:
            print("✗ 蓝牙设备名称设置失败")
            return False
    def __set_device_uuids(self, uuids):
        """设置蓝牙设备UUIDS"""
        #print(f"\n=== 设置蓝牙设备UUIDS: {uuids} ===")
        response = self.send_at_command(f"AT+UUIDS={uuids}", wait_time=0.2)
        if response and "OK" in response.upper():
            print("✓ 蓝牙设备UUIDS设置成功")
            return True
        else:
            print("✗ 蓝牙设备UUIDS设置失败")
            return False

    def __set_device_uuidn(self, uuidn):
        """设置蓝牙设备UUIDN"""
        #print(f"\n=== 设置蓝牙设备UUIDN: {uuidn} ===")
        response = self.send_at_command(f"AT+UUIDN={uuidn}", wait_time=0.2)
        if response and "OK" in response.upper():
            print("✓ 蓝牙设备UUIDN设置成功")
            return True
        else:
            print("✗ 蓝牙设备UUIDN设置失败")
            return False

    def __set_device_uuidw(self, uuidw):
        """设置蓝牙设备UUIDW"""
        #print(f"\n=== 设置蓝牙设备UUIDW: {uuidw} ===")
        response = self.send_at_command(f"AT+UUIDW={uuidw}", wait_time=0.2)
        if response and "OK" in response.upper():
            print("✓ 蓝牙设备UUIDW设置成功")
            return True
        else:
            print("✗ 蓝牙设备UUIDW设置失败")
            return False

    def __set_device_mac(self, mac):
        """设置蓝牙设备MAC地址"""
        if len(mac) != 12:
            print(f"✗ MAC地址格式错误: {mac}（应为12位）")
            return False
        #print(f"\n=== 设置蓝牙设备MAC地址: {mac} ===")
        response = self.send_at_command(f"AT+MAC={mac}", wait_time=0.2)
        if response and "OK" in response.upper():
            print("✓ 蓝牙设备MAC地址设置成功")
            self.sn = mac[0:6]
            self.id = mac[8:12]
            return True
        else:
            print("✗ 蓝牙设备MAC地址设置失败")
            return False

    def __connect_slave_ble(self, slave_mac, mac_type=0):
        """
        连接从机蓝牙（仅限主机调用）

        :param slave_mac: 从机MAC地址（12位，不含冒号或含冒号均可）
        :param mac_type: MAC类型（0：静态 1：动态）
        :return: 是否连接成功
        """
        # 验证MAC地址格式
        clean_mac = slave_mac.replace(':', '').replace('-', '')
        if len(clean_mac) != 12:
            print(f"✗ MAC地址格式错误: {slave_mac}（应为12位）")
            return False

        if mac_type not in [0, 1]:
            print(f"✗ MAC类型错误: {mac_type}（应为0或1）")
            return False

        # print(f"\n=== 连接从机蓝牙 ===")
        # print(f"   从机MAC: {slave_mac}")
        # print(f"   MAC类型: {'静态' if mac_type == 0 else '动态'}")

        command = f"AT+CONN={clean_mac},{mac_type}"
        response = self.send_at_command(command, wait_time=5)

        # 期望响应: +CONNECTED:{mac_type},{mac}
        expected_response = f"+CONNECTED:{mac_type},{clean_mac.lower()}"

        if response and ("+CONNECTED" in response.upper() or "OK" in response.upper()):
            print(f"✓ 从机蓝牙连接成功")
            return True
        else:
            print(f"✗ 从机蓝牙连接失败")
            return False

    def connect_slave_ble_by_address(self, slave_address):
        #通过modbus-rtu从机地址进行连接
        if not (0 <= slave_address <= 255 )or(self.connect() == False):
            return False
        ret = self.__connect_slave_ble(f"{self.sn}{slave_address:02x}{self.id}")
        self.disconnect()
        return ret

    def disconnect_device(self, device_type=0):
        """
        断开蓝牙连接

        :param device_type: 设备类型（0：断开从设备 1：断开主设备）
                           - MAX02主从一体模块可选0或1
                           - MAX01从机模块只能选1
        :return: 是否断开成功
        """
        if device_type not in [0] or not self.connect():
            print(f"✗ 设备类型错误: {device_type}（应为0）")
            return False

        device_name = "从设备" if device_type == 0 else "主设备"
        #print(f"\n=== 断开{device_name}连接 ===")

        command = f"AT+DISCONN={device_type}"
        response = self.send_at_command(command, wait_time=1)
        ret = False
        # 断开从设备，期望响应: +DISCONN:，错误响应: ERROR
        if response and "ERROR" not in response.upper() and "+DISCONN" in response.upper():
            print(f"✓ {device_name}断开成功")
            ret =  True
        elif response and "ERROR" in response.upper():
            print(f"✗ {device_name}断开失败（返回ERROR）")
            ret =  False
        else:
            print(f"✗ {device_name}断开失败")
            ret =  False
        self.disconnect()
        return ret

class MyModbus(BluetoothATConfig):
    def __init__(self, port='COM11', baudrate=115200, timeout=2):
        self.slave_address = []
        super().__init__(port, baudrate, timeout)  # 调用父类构造函数

    def add_slave(self, slave_id):
        """
        添加从机到列表（初始出错次数为 0）
        Args:
            slave_id: 从机地址（整数）
        """
        # 检查是否已存在
        for slave_dict in self.slave_address:
            if slave_id in slave_dict:
                return  # 已存在，不重复添加

        # 添加新从机，出错次数初始化为 0
        self.slave_address.append({slave_id: 0})

    def remove_slave(self, slave_id):
        """
        从列表中移除从机

        Args:
            slave_id: 从机地址（整数）
        """
        self.slave_address = [d for d in self.slave_address if slave_id not in d]

    def increment_error_count(self, slave_id):
        """
        增加指定从机的出错次数
        Args:
            slave_id: 从机地址（整数）
        """
        for slave_dict in self.slave_address:
            if slave_id in slave_dict:
                slave_dict[slave_id] += 1
                print(f"⚠ 从机 {slave_id} 出错次数: {slave_dict[slave_id]}")
                return

    def get_error_count(self, slave_id):
        """
        获取指定从机的出错次数
        Args:
            slave_id: 从机地址（整数）

        Returns:
            int: 出错次数，如果从机不存在则返回 -1
        """
        for slave_dict in self.slave_address:
            if slave_id in slave_dict:
                return slave_dict[slave_id]
        return -1

    def reset_error_count(self, slave_id):
        """
        重置指定从机的出错次数为 0

        Args:
            slave_id: 从机地址（整数）
        """
        for slave_dict in self.slave_address:
            if slave_id in slave_dict:
                slave_dict[slave_id] = 0
                print(f"✓ 从机 {slave_id} 出错次数已重置")
                return

    def get_slave_ids(self):
        """
        获取所有从机地址列表

        Returns:
            list: 从机地址列表（整数）
        """
        return [list(d.keys())[0] for d in self.slave_address]

    def get_slave_count(self):
        """
        获取从机数量

        Returns:
            int: 从机数量
        """
        return len(self.slave_address)

    def clear_slaves(self):
        """清空所有从机"""
        self.slave_address.clear()
        # 扫描设备----并连接

    def slaves_scan(self, slaves_list):
        if not slaves_list or self.get_slave_count() > 3:
            return False

        # 如果已有连接的从机，先断开
        if self.get_slave_count() > 0:
            self.disconnect_device()
            self.clear_slaves()

        # 尝试连接每个从机
        for slave in slaves_list:
            print(f"正在尝试连接从机 {slave}...")
            if self.connect_slave_ble_by_address(slave):
                self.add_slave(slave)  # 添加到列表，出错次数初始化为 0

        # 如果没有成功连接任何从机，返回失败
        if self.get_slave_count() == 0:
            return False

        master = modbus_rtu.RtuMaster(self.ser)
        master.set_timeout(2)  # 增加超时时间
        master.set_verbose(False)
        print(f"已连接的从机列表:{self.slave_address}")
        # 扫描已连接的从机设备
        for slave_dict in self.slave_address:
            slave_id = list(slave_dict.keys())[0]
            try:
                response = master.execute(slave_id, cst.READ_HOLDING_REGISTERS, 6, 1)
                print(f'✓ 从机 {slave_id} 读取成功: {response}')
                # 成功则重置出错次数
                self.reset_error_count(slave_id)
            except Exception as e:
                print(f"✗ 从机 {slave_id} 读取失败: {str(e)}")
                # 失败则增加出错次数
                self.increment_error_count(slave_id)

        self.disconnect()
        master.close()  # 关闭串口连接
        return self.get_slave_count() > 0

    # 写入从机单个保持寄存器值
    def write_hold_register(self,slaveID, address, data):
        #ret = -1
        try:
            master = modbus_rtu.RtuMaster(self.ser)
            master.set_timeout(1)  # 设置超时时间
            master.set_verbose(True)

            # 给指定设备的寄存器写值  master.execute(设备地址, 写的功能码6, 寄存器地址, output_value=写入的值)
            try:
                response = master.execute(slaveID, 6, address, output_value=data)
                print('写入返回结果----->', response)  # 返回一个数组，第一个为寄存器地址，第二个为里面的值
                ret = True
            except Exception as e:
                print(f"Error 从机{slaveID}号未写入数据: {str(e)}")
                ret = False
                # 失败则增加出错次数
                self.increment_error_count(address)

            self.disconnect()
            master.close()  # 关闭串口连接

        except Exception as exc:
            print(str(exc))
            ret = False

        return ret

    # 写入从机多个保持寄存器值
    def write_multple_registers(self,slaveID, address, data):

        try:
            master = modbus_rtu.RtuMaster(self.ser)
            master.set_timeout(1)  # 设置超时时间
            master.set_verbose(True)

            # 给指定设备的寄存器写值  master.execute(设备地址, 写的功能码6, 寄存器地址, output_value=写入的值)
            try:
                # master.execute(slaveID,cst.WRITE_MULTIPLE_REGISTERS,address,output_value=[0,0,0,0])
                response = master.execute(slaveID, 16, address, output_value=data)
                print('写入返回结果----->', response)  # 返回一个数组，第一个为寄存器地址，第二个为里面的值
                ret = True
            except Exception as e:
                print(f"Error 从机{slaveID}号未写入数据: {str(e)}")
                ret = False
                # 失败则增加出错次数
                self.increment_error_count(address)

            self.disconnect()
            master.close()  # 关闭串口连接

        except Exception as exc:
            print(str(exc))
            ret = False

        return ret

    # 获取从机 寄存器值
    def get_hold_register(self,address, start_index, num):
        read = []
        # alarm = ""
        try:
            master = modbus_rtu.RtuMaster(self.ser)
            master.set_timeout(1)  # 设置超时时间
            master.set_verbose(True)

            # 读保持寄存器  cst.READ_HOLDING_REGISTERS  3
            try:
                read = master.execute(address, cst.READ_HOLDING_REGISTERS, start_index,
                                      num)  # 读取从机slaveID的保持寄存器 从startid开始，读num个保持寄存器
                print(read)
                # alarm = "正常"
            # except modbus_exceptions.ModbusError:
            except Exception as e:
                print(f"Error 从机{address}号未读取到数据: {str(e)}")
                # 失败则增加出错次数
                self.increment_error_count(address)
            self.disconnect()
            master.close()  # 关闭串口连接

            # return list(red), alarm
        except Exception as exc:
            print(str(exc))
            # alarm = (str(exc))

        # return read, alarm  ##如果异常就返回[],故障信息
        return read

    @staticmethod
    def string_to_reg(text: str, max_reg_len: int = 100) -> Tuple[bool, List[int], int]:
        """
        将字符串按字节拷贝到寄存器数组中（模拟C语言的reg_string_to_u16）

        编码规则：
        - 字符串使用GBK编码
        - 每个寄存器(16位)存储2个字节，小端模式（低字节在前）
        - 字符串末尾自动添加'\0'结束符

        :param text: 要写入的字符串
        :param max_reg_len: 最大寄存器长度
        :return: (成功标志, 寄存器数据列表, 使用的寄存器个数)
                 成功: (True, reg_data, reg_count)
                 失败: (False, [], 错误码) 错误码: -1=空字符串, -2=超出最大长度
        """
        if not text:
            return False, [], -1

        try:
            # 字符串转为GBK编码字节
            encoded = text.encode('gbk')
        except UnicodeEncodeError as e:
            print(f"✗ 字符串编码失败: {e}")
            return False, [], -3

        size_byte = len(encoded) + 1  # 包含结束符'\0'
        need_word = (size_byte + 1) // 2  # 向上取整，每个word 2字节

        # 检查寄存器范围是否合法
        if need_word > max_reg_len:
            print(f"✗ 字符串过长，需要{need_word}个寄存器，超过最大值{max_reg_len}")
            return False, [], -2

        # 创建寄存器缓冲区并初始化为0
        reg_buffer = [0] * need_word

        # 将字节数据填充到寄存器中（小端模式）
        # 注意：encoded 的长度是 size_byte - 1，最后一个字节是虚拟的 '\0'
        for i in range(0, size_byte, 2):
            word_index = i // 2
            if i + 1 < size_byte:
                # 两个字节组成一个16位寄存器（低字节在前，小端模式）
                low_byte = encoded[i] if i < len(encoded) else 0
                high_byte = encoded[i + 1] if (i + 1) < len(encoded) else 0
                reg_buffer[word_index] = low_byte | (high_byte << 8)
            else:
                # 最后一个字节（奇数长度时），高字节为0
                low_byte = encoded[i] if i < len(encoded) else 0
                reg_buffer[word_index] = low_byte

        return True, reg_buffer, need_word

    @staticmethod
    def reg_to_string(reg_data: List[int]) -> str:
        """
        从寄存器数组中读取字符串数据（模拟C语言的reg_u16_to_string）

        解码规则：
        - 每个寄存器(16位)拆分为2个字节，小端模式（低字节在前）
        - 遇到'\0'结束符停止读取
        - 使用GBK编码解码为字符串

        :param reg_data: 寄存器数据列表
        :return: 解码后的字符串，失败返回空字符串
        """
        if not reg_data:
            return ""

        # 计算字节缓冲区长度
        buf_len = len(reg_data) * 2
        byte_buffer = bytearray(buf_len)

        # 将寄存器数据转换为字节数组（小端模式）
        for i in range(len(reg_data)):
            reg_value = reg_data[i]
            # 确保寄存器值在有效范围内
            if reg_value < 0 or reg_value > 0xFFFF:
                print(f"⚠ 警告: 寄存器值 {reg_value} 超出16位范围")
                reg_value = reg_value & 0xFFFF  # 截断为16位

            byte_buffer[i * 2] = reg_value & 0xFF  # 低字节
            byte_buffer[i * 2 + 1] = (reg_value >> 8) & 0xFF  # 高字节

        # 查找字符串结束符 '\0'
        try:
            null_index = byte_buffer.index(0)
            byte_buffer = byte_buffer[:null_index]
        except ValueError:
            pass  # 没有找到结束符，使用全部数据

        # 如果缓冲区为空，直接返回空字符串
        if not byte_buffer:
            return ""

        # 解码为字符串
        try:
            result = byte_buffer.decode('gbk')
        except UnicodeDecodeError as e:
            print(f"⚠ GBK解码警告: {e}，使用忽略错误模式")
            result = byte_buffer.decode('gbk', errors='ignore')

        return result

    def read_slave_string(self, slave_id: int, reg_start: int, reg_count: int) -> str:
        """
        读取从机保持寄存器并转换为字符串

        :param slave_id: 从机地址
        :param reg_start: 起始寄存器地址
        :param reg_count: 读取寄存器个数
        :return: 转换后的字符串，失败返回空字符串
        """
        if reg_count <= 0:
            print(f"✗ 读取参数错误: reg_count={reg_count} 必须大于0")
            return ""

        # 读取寄存器数据
        try:
            reg_data = self.get_hold_register(slave_id, reg_start, reg_count)
        except Exception as e:
            print(f"✗ 读取从机 {slave_id} 寄存器异常: {e}")
            return ""

        if not reg_data:
            print(f"✗ 读取从机 {slave_id} 寄存器 [{reg_start}:{reg_start + reg_count}] 失败")
            return ""

        # 转换为字符串
        text = self.reg_to_string(reg_data)
        print(f"✓ 读取从机 {slave_id} 寄存器 [{reg_start}:{reg_start + reg_count}] 成功")
        print(f"  寄存器数据: {reg_data}")
        print(f"  转换字符串: \"{text}\"")

        return text

    def write_slave_string(self, slave_id: int, reg_start: int, text: str) -> bool:
        """
        将字符串写入从机保持寄存器

        :param slave_id: 从机地址
        :param reg_start: 起始寄存器地址
        :param text: 要写入的字符串
        :return: 是否写入成功
        """
        if not text:
            print(f"✗ 写入失败: 字符串为空")
            return False

        # 字符串转寄存器
        success, reg_data, reg_count = self.string_to_reg(text)

        if not success:
            error_msg = {
                -1: "字符串为空",
                -2: "字符串过长，超出寄存器限制",
                -3: "字符串编码失败"
            }
            print(f"✗ 字符串转换失败: {error_msg.get(reg_count, f'未知错误码 {reg_count}')}")
            return False

        # 写入寄存器
        try:
            ret = self.write_multple_registers(slave_id, reg_start, reg_data)
        except Exception as e:
            print(f"✗ 写入从机 {slave_id} 寄存器异常: {e}")
            return False

        if ret == 0:
            print(f"✓ 写入从机 {slave_id} 寄存器 [{reg_start}:{reg_start + reg_count}] 成功")
            print(f"  字符串: \"{text}\"")
            print(f"  寄存器数据: {reg_data}")
            print(f"  使用寄存器数: {reg_count}")
            return True
        else:
            print(f"✗ 写入从机 {slave_id} 寄存器 [{reg_start}:{reg_start + reg_count}] 失败")
            return False





