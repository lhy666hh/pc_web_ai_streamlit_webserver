"""
God Eye Stream - 视频流处理模块
提供实时视频帧获取和图像保存功能
支持外部调用实时打开和关闭视频流
"""
import requests
from PIL import Image
import cv2
import numpy as np
import io
from datetime import datetime
from typing import Optional, Callable
import threading
import queue
import logging

# 配置日志
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)


class GodEyeStream:
    """视频流处理类，用于从MJPEG流中获取实时图像"""

    def __init__(self, camera_ip: str = "192.168.1.4",
                 stream_port: int = 81,
                 buffer_size: int = 5,
                 reconnect_interval: float = 1.0):
        """
        初始化视频流处理器

        Args:
            camera_ip: 摄像头IP地址（例如: "192.168.1.4"）
            stream_port: 视频流端口号（默认: 81）
            buffer_size: 帧缓冲区大小（多线程模式使用）
            reconnect_interval: 重连间隔时间（秒）
        """
        # 根据IP地址和端口拼接URL
        self.camera_ip = camera_ip
        self.stream_port = stream_port
        self.target_url = f"http://{camera_ip}/"
        self.stream_url = f"http://{camera_ip}:{stream_port}/stream"

        self.buffer_size = buffer_size
        self.reconnect_interval = reconnect_interval

        # 会话管理
        self.session = None
        
        # 线程控制
        self.frame_queue = queue.Queue(maxsize=buffer_size)
        self.stop_event = threading.Event()
        self.is_running = False
        self.capture_thread = None
        self.display_thread = None
        
        # 状态标志
        self._lock = threading.Lock()
        self.last_frame = None
        self.frame_count = 0
        
        logger.info("GodEyeStream 初始化完成")

    def _connect(self):
        """建立会话连接"""
        with self._lock:
            if self.session is None:
                self.session = requests.Session()
                logger.debug("会话连接已建立")

    def test_connection(self) -> bool:
        """
        测试连接是否正常
        
        Returns:
            bool: 连接是否成功
        """
        try:
            response = requests.get(self.target_url, timeout=5)
            logger.info(f"网站状态码: {response.status_code}")
            return response.status_code == 200
        except Exception as e:
            logger.error(f"连接测试失败: {e}")
            return False

    def get_latest_frame(self) -> Optional[np.ndarray]:
        """
        获取最新的视频帧（非阻塞）
        
        Returns:
            np.ndarray: BGR格式的图像数组，无帧返回None
        """
        with self._lock:
            return self.last_frame.copy() if self.last_frame is not None else None

    def start_stream(self, callback: Optional[Callable] = None):
        """
        启动视频流（后台运行）
        
        Args:
            callback: 可选的回调函数，每帧调用 callback(frame)
        """
        if self.is_running:
            logger.warning("视频流已在运行中")
            return
        
        logger.info("启动视频流...")
        self.is_running = True
        self.stop_event.clear()
        self.frame_count = 0
        
        # 启动捕获线程
        self._connect()
        self.capture_thread = threading.Thread(
            target=self._capture_frames_with_callback, 
            args=(callback,),
            daemon=True
        )
        self.capture_thread.start()
        logger.info("视频流已启动")

    def stop_stream(self):
        """
        停止视频流
        """
        if not self.is_running:
            logger.warning("视频流未在运行")
            return
        
        logger.info("停止视频流...")
        self.is_running = False
        self.stop_event.set()
        
        # 等待线程结束
        if self.capture_thread:
            self.capture_thread.join(timeout=3)
            self.capture_thread = None
        
        if self.display_thread:
            self.display_thread.join(timeout=3)
            self.display_thread = None
        
        # 清空队列
        while not self.frame_queue.empty():
            try:
                self.frame_queue.get_nowait()
            except queue.Empty:
                break
        
        logger.info("视频流已停止")

    def is_stream_running(self) -> bool:
        """
        检查视频流是否在运行
        
        Returns:
            bool: 视频流运行状态
        """
        return self.is_running



    def save_image(self, output_path: str = "captured_image.jpg", 
                   add_timestamp: bool = True) -> bool:
        """
        捕获并保存一张图像到文件
        
        Args:
            output_path: 输出文件路径
            add_timestamp: 是否在图像上添加时间戳
            
        Returns:
            bool: 保存是否成功
        """
        try:
            # 如果视频流正在运行，使用最新帧
            if self.is_running:
                frame = self.get_latest_frame()
                if frame is None:
                    logger.warning("暂无可用帧，等待捕获...")
                    # 等待最多3秒获取帧
                    for _ in range(30):
                        frame = self.get_latest_frame()
                        if frame is not None:
                            break
                        self.stop_event.wait(0.1)
            else:
                # 如果视频流未运行，临时获取一帧
                frame = self._capture_single_frame()
            
            if frame is None:
                logger.error("未能获取到图像帧")
                return False

            # 如果需要添加时间戳
            if add_timestamp:
                timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                font = cv2.FONT_HERSHEY_SIMPLEX
                cv2.putText(frame, timestamp, (10, 30), font, 0.8, 
                           (255, 255, 255), 2, cv2.LINE_AA)

            # 保存图像
            success = cv2.imwrite(output_path, frame)
            if success:
                logger.info(f"图像已保存到: {output_path}")
            else:
                logger.error(f"保存图像失败: {output_path}")
            return success
        except Exception as e:
            logger.error(f"保存图像时发生错误: {e}")
            return False

    def _capture_single_frame(self) -> Optional[np.ndarray]:
        """
        临时捕获单帧（用于save_image当流未运行时）
        
        Returns:
            np.ndarray: BGR格式的图像数组，失败返回None
        """
        self._connect()
        
        try:
            response = self.session.get(self.stream_url, stream=True, timeout=5)
            bytes_data = bytes()

            for chunk in response.iter_content(chunk_size=1024):
                bytes_data += chunk

                # 查找JPEG帧的开始和结束标记
                start = bytes_data.find(b'\xff\xd8')  # JPEG开始标记
                end = bytes_data.find(b'\xff\xd9')    # JPEG结束标记

                if start != -1 and end != -1:
                    jpg = bytes_data[start:end + 2]

                    # 将JPEG数据转换为OpenCV图像
                    image = Image.open(io.BytesIO(jpg))
                    img_array = np.array(image)
                    img_cv = cv2.cvtColor(img_array, cv2.COLOR_RGB2BGR)
                    
                    return img_cv

            return None
        except Exception as e:
            logger.error(f"获取帧失败: {e}")
            return None

    def _capture_frames_with_callback(self, callback: Optional[Callable] = None):
        """
        后台线程：持续捕获视频帧并放入队列
        
        Args:
            callback: 可选的回调函数
        """
        retry_count = 0
        max_retries = 5
        
        while not self.stop_event.is_set():
            try:
                response = self.session.get(self.stream_url, stream=True, timeout=10)
                bytes_data = bytes()
                retry_count = 0  # 重置重试计数

                for chunk in response.iter_content(chunk_size=1024):
                    if self.stop_event.is_set():
                        break

                    bytes_data += chunk

                    # 查找JPEG帧的开始和结束标记
                    start = bytes_data.find(b'\xff\xd8')  # JPEG开始标记
                    end = bytes_data.find(b'\xff\xd9')    # JPEG结束标记

                    if start != -1 and end != -1:
                        jpg = bytes_data[start:end + 2]
                        bytes_data = bytes_data[end + 2:]

                        try:
                            # 将JPEG数据转换为OpenCV图像
                            image = Image.open(io.BytesIO(jpg))
                            img_array = np.array(image)
                            img_cv = cv2.cvtColor(img_array, cv2.COLOR_RGB2BGR)
                            
                            # 更新最新帧
                            with self._lock:
                                self.last_frame = img_cv.copy()
                                self.frame_count += 1
                            
                            # 如果队列已满，丢弃最旧的帧
                            if self.frame_queue.full():
                                try:
                                    self.frame_queue.get_nowait()
                                except queue.Empty:
                                    pass
                            
                            # 将新帧放入队列
                            self.frame_queue.put_nowait(img_cv)
                            
                            # 调用回调函数
                            if callback:
                                try:
                                    callback(img_cv)
                                except Exception as e:
                                    logger.error(f"回调函数错误: {e}")
                                    
                        except Exception as e:
                            logger.error(f"帧处理错误: {e}")
                            
            except Exception as e:
                retry_count += 1
                logger.error(f"捕获错误 (尝试 {retry_count}/{max_retries}): {e}")
                
                if retry_count >= max_retries:
                    logger.error("达到最大重试次数，停止捕获")
                    self.is_running = False
                    break
                    
                # 等待后重试
                if not self.stop_event.is_set():
                    self.stop_event.wait(self.reconnect_interval)
        
        logger.info("捕获线程已结束")

    def display_stream_async(self, window_name: str = 'God Eye Stream',
                             add_timestamp: bool = True):
        """
        异步显示视频流（非阻塞）
        
        Args:
            window_name: 窗口名称
            add_timestamp: 是否在图像上添加时间戳
        """
        if not self.is_running:
            logger.error("请先调用 start_stream() 启动视频流")
            return
        
        # 启动显示线程
        self.display_thread = threading.Thread(
            target=self._display_loop,
            args=(window_name, add_timestamp),
            daemon=True
        )
        self.display_thread.start()
        logger.info("显示线程已启动")

    def _display_loop(self, window_name: str, add_timestamp: bool):
        """
        显示循环（在独立线程中运行）
        """
        logger.info(f"开始显示视频流: {window_name}")
        display_count = 0
        
        try:
            while self.is_running and not self.stop_event.is_set():
                try:
                    # 从队列获取帧（超时1秒）
                    frame = self.frame_queue.get(timeout=1)
                    
                    if frame is not None:
                        display_count += 1
                        
                        # 在图像上添加时间戳
                        if add_timestamp:
                            timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                            font = cv2.FONT_HERSHEY_SIMPLEX
                            cv2.putText(frame, timestamp, (10, 30), font, 0.8, 
                                       (255, 255, 255), 2, cv2.LINE_AA)

                        # 显示图像
                        cv2.imshow(window_name, frame)

                        # 按'q'键退出
                        key = cv2.waitKey(1) & 0xFF
                        if key == ord('q'):
                            logger.info("用户按下 'q' 键，停止视频流")
                            self.stop_stream()
                            break

                        # 每60帧打印一次状态
                        if display_count % 60 == 0:
                            logger.info(f"已显示 {display_count} 帧")
                            
                except queue.Empty:
                    # 队列为空，继续等待
                    continue
        except Exception as e:
            logger.error(f"显示错误: {e}")
        finally:
            cv2.destroyAllWindows()
            logger.info(f"显示完成，共显示 {display_count} 帧")

    def display_stream(self, num_frames: int = 0, 
                       window_name: str = 'God Eye Stream',
                       add_timestamp: bool = True,
                       blocking: bool = True):
        """
        显示连续视频流
        
        Args:
            num_frames: 要显示的帧数（0表示无限，仅在blocking=True时有效）
            window_name: 窗口名称
            add_timestamp: 是否在图像上添加时间戳
            blocking: 是否阻塞等待（True=同步显示，False=异步显示）
        """
        if blocking:
            self._display_stream_blocking(num_frames, window_name, add_timestamp)
        else:
            self.start_stream()
            self.display_stream_async(window_name, add_timestamp)

    def _display_stream_blocking(self, num_frames: int = 0,
                                 window_name: str = 'God Eye Stream',
                                 add_timestamp: bool = True):
        """
        阻塞模式显示视频流（同步）
        """
        logger.info(f"启动阻塞模式视频流显示: {window_name}")
        
        # 启动视频流
        self.start_stream()
        
        frame_count = 0
        try:
            while self.is_running and not self.stop_event.is_set():
                # 如果指定了帧数限制，检查是否达到
                if num_frames > 0 and frame_count >= num_frames:
                    logger.info(f"已达到指定帧数: {num_frames}")
                    break
                    
                try:
                    # 从队列获取帧（超时1秒）
                    frame = self.frame_queue.get(timeout=1)
                    
                    if frame is not None:
                        frame_count += 1
                        
                        # 在图像上添加时间戳
                        if add_timestamp:
                            timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                            font = cv2.FONT_HERSHEY_SIMPLEX
                            cv2.putText(frame, timestamp, (10, 30), font, 0.8, 
                                       (255, 255, 255), 2, cv2.LINE_AA)

                        # 显示图像
                        cv2.imshow(window_name, frame)

                        # 按'q'键退出
                        if cv2.waitKey(1) & 0xFF == ord('q'):
                            logger.info("用户中断显示")
                            break

                        # 每30帧打印一次状态
                        if frame_count % 30 == 0:
                            logger.info(f"已显示 {frame_count} 帧")
                            
                except queue.Empty:
                    # 队列为空，继续等待
                    continue
        except Exception as e:
            logger.error(f"显示错误: {e}")
        finally:
            # 停止视频流
            self.stop_stream()
            cv2.destroyAllWindows()
            logger.info(f"显示完成，共显示 {frame_count} 帧")

    def close(self):
        """关闭会话连接和资源"""
        logger.info("关闭 GodEyeStream...")
        
        # 停止视频流
        if self.is_running:
            self.stop_stream()
        
        # 关闭会话
        with self._lock:
            if self.session:
                self.session.close()
                self.session = None
                logger.debug("会话已关闭")
        
        # 清空队列
        while not self.frame_queue.empty():
            try:
                self.frame_queue.get_nowait()
            except queue.Empty:
                break
        
        logger.info("GodEyeStream 已关闭")

    def __enter__(self):
        """支持上下文管理器"""
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        """支持上下文管理器"""
        self.close()
        return False


# 使用示例
if __name__ == "__main__":
    print("=" * 60)
    print("God Eye Stream - 视频流测试")
    print("=" * 60)

    # 创建GodEyeStream实例
    with GodEyeStream() as eye_stream:
        # 测试连接
        if not eye_stream.test_connection():
            logger.error("无法连接到视频流服务器")
            exit(1)

        print("\n请选择操作模式:")
        print("1. 阻塞模式显示视频流 (按'q'退出)")
        print("2. 非阻塞模式 - 启动/停止控制")
        print("3. 捕获并保存单张图像")
        print("4. 实时获取帧示例")

        choice = input("\n请输入选项 (1-4): ").strip()

        if choice == "1":
            # 阻塞模式：同步显示
            print("\n[模式1] 阻塞模式显示视频流")
            eye_stream.display_stream(window_name='实时监控', add_timestamp=True)

        elif choice == "2":
            # 非阻塞模式：外部控制启停
            print("\n[模式2] 非阻塞模式 - 外部控制启停")
            print("启动视频流...")
            eye_stream.start_stream()

            # 异步显示
            eye_stream.display_stream_async(window_name='实时监控')

            print("视频流已启动，运行5秒后自动停止...")
            import time
            time.sleep(5)

            print("停止视频流...")
            eye_stream.stop_stream()
            print("视频流已停止")

        elif choice == "3":
            # 保存图像
            print("\n[模式3] 捕获并保存图像")
            filename = input("请输入保存文件名 (默认captured_image.jpg): ").strip() or "captured_image.jpg"
            success = eye_stream.save_image(filename, add_timestamp=True)
            if success:
                print(f"✓ 图像已成功保存到: {filename}")
            else:
                print(f"✗ 保存图像失败")

        elif choice == "4":
            # 实时获取帧示例
            print("\n[模式4] 实时获取帧示例")
            print("启动视频流...")
            eye_stream.start_stream()

            import time
            print("获取5帧图像...")
            for i in range(5):
                time.sleep(1)  # 等待1秒
                frame = eye_stream.get_latest_frame()
                if frame is not None:
                    print(f"  帧 {i+1}: 尺寸={frame.shape}, 类型={frame.dtype}")
                else:
                    print(f"  帧 {i+1}: 暂无数据")

            print("停止视频流...")
            eye_stream.stop_stream()

        else:
            print("无效选项")

    print("\n测试完成！")
