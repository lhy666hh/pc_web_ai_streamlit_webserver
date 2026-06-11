import edge_tts
import asyncio
import pygame  # 用于播放音频
import logging
import os
from typing import Optional, Dict
from pathlib import Path
import json
from concurrent.futures import ThreadPoolExecutor
import threading
# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# 默认配置
class TTSConfig:
    """TTS配置类"""
    DEFAULT_OUTPUT_DIR = "audio_output"
    DEFAULT_FILE_FORMAT = "mp3"
    MAX_TEXT_LENGTH = 5000  # 最大文本长度
    
    @classmethod
    def get_output_path(cls, filename: str = None) -> Path:
        """获取输出路径"""
        output_dir = Path(cls.DEFAULT_OUTPUT_DIR)
        output_dir.mkdir(exist_ok=True)
        
        if filename is None:
            import time
            timestamp = int(time.time())
            filename = f"tts_{timestamp}.{cls.DEFAULT_FILE_FORMAT}"
        
        return output_dir / filename

# 角色与 Edge-TTS 音色的映射（可自由修改）
ROLE_VOICE_MAP: Dict[str, str] = {
    "管家": "zh-CN-YunxiNeural",      # 男声，稳重
    "朋友": "zh-CN-XiaoxiaoNeural",   # 女声，亲切
    "老师": "zh-CN-YunyangNeural",    # 男声，成熟
    "萝莉": "zh-CN-XiaoyiNeural",     # 女声，可爱
    "默认": "zh-CN-XiaoxiaoNeural",
    "新闻": "zh-CN-YunjianNeural",    # 男声，新闻播报
    "客服": "zh-CN-XiaohanNeural",    # 女声，客服风格
    "儿童": "zh-CN-XiaomengNeural",   # 女声，儿童风格
    "青年": "zh-CN-YunhaoNeural",     # 男声，青年风格
    "老年": "zh-CN-YunzeNeural",      # 男声，老年风格
    "温柔": "zh-CN-XiaorouNeural",    # 女声，温柔风格
    "活力": "zh-CN-XiaochenNeural",   # 女声，活力风格
}

# 可用音色列表（供参考）
AVAILABLE_VOICES = [
    "zh-CN-XiaoxiaoNeural",   # 女声 - 通用
    "zh-CN-YunxiNeural",      # 男声 - 通用
    "zh-CN-YunjianNeural",    # 男声 - 新闻
    "zh-CN-YunyangNeural",    # 男声 - 成熟
    "zh-CN-XiaoyiNeural",     # 女声 - 可爱
    "zh-CN-YunhaoNeural",     # 男声 - 青年
    "zh-CN-YunzeNeural",      # 男声 - 老年
    "zh-CN-XiaohanNeural",    # 女声 - 客服
    "zh-CN-XiaomengNeural",   # 女声 - 儿童
    "zh-CN-XiaorouNeural",    # 女声 - 温柔
    "zh-CN-XiaochenNeural",   # 女声 - 活力
]

# 全局线程池
_tts_executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="TTS")


def speak_non_blocking(text: str, role: str = "默认",
                       output_file: Optional[str] = None,
                       callback: Optional[callable] = None) -> threading.Thread:
    """
    非阻塞式语音合成（在线程中执行）
    
    特性：
    - 自动生成唯一的临时文件名
    - 播放完成后自动清理音频文件
    - 自动管理 pygame mixer 资源
    - 不会影响下一次音频播放

    Args:
        text: 文本内容
        role: 角色名称
        output_file: 输出文件路径（可选，不提供则自动生成临时文件）
        callback: 可选的回调函数，接收bool参数（True=成功，False=失败）

    Returns:
        Thread: 后台线程对象，可用于查询状态
    """
    import time
    import uuid
    
    # 如果没有指定输出文件，生成唯一的临时文件名
    if output_file is None:
        timestamp = int(time.time() * 1000)
        unique_id = str(uuid.uuid4())[:8]
        output_file = f"temp_tts_{timestamp}_{unique_id}.mp3"
    
    def _run_tts_and_cleanup():
        """在后台线程中执行TTS并自动清理资源"""
        try:
            # 执行语音合成和播放
            result = asyncio.run(text_to_speech(text, role, output_file))
            
            # 通知回调
            if callback:
                callback(result)
            
        except Exception as e:
            logger.error(f"后台TTS失败: {e}")
            if callback:
                callback(False)
        finally:
            # 无论成功或失败，都清理音频文件
            try:
                if os.path.exists(output_file):
                    os.remove(output_file)
                    logger.debug(f"已清理临时音频文件: {output_file}")
            except Exception as e:
                logger.warning(f"清理音频文件失败: {e}")
            
            # 确保 pygame mixer 资源被释放
            try:
                if pygame.mixer.get_init():
                    pygame.mixer.music.stop()
                    pygame.mixer.music.unload()
                    # 不quit，保持mixer初始化状态以便下次使用
            except Exception as e:
                logger.warning(f"清理pygame资源失败: {e}")

    # 创建并启动后台线程
    thread = threading.Thread(target=_run_tts_and_cleanup, daemon=True)
    thread.start()
    return thread

async def text_to_speech(text: str, role: str = "默认", output_file: str = "output.mp3", 
                        cancel_event: Optional[asyncio.Event] = None) -> bool:
    """根据角色生成语音并播放
    
    Args:
        text: 要转换的文本内容
        role: 角色名称，默认为"默认"
        output_file: 输出音频文件路径，默认为"output.mp3"
        cancel_event: 可选的取消事件，用于外部取消操作
        
    Returns:
        bool: 是否成功完成语音生成和播放
    """
    # 输入验证
    if not text or not text.strip():
        logger.warning("文本内容为空")
        return False
    
    if not isinstance(text, str):
        logger.error("文本必须是字符串类型")
        return False
    
    # 检查文本长度
    if len(text) > TTSConfig.MAX_TEXT_LENGTH:
        logger.warning(f"文本长度超过限制 ({len(text)} > {TTSConfig.MAX_TEXT_LENGTH})")
        return False
    
    # 获取音色
    voice = ROLE_VOICE_MAP.get(role)
    if voice is None:
        logger.warning(f"角色 '{role}' 不存在，使用默认音色")
        voice = ROLE_VOICE_MAP["默认"]
    
    try:
        # 确保输出目录存在
        output_path = Path(output_file)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        
        logger.info(f"开始生成语音 - 角色: {role}, 音色: {voice}")
        communicate = edge_tts.Communicate(text, voice)
        await communicate.save(str(output_path))
        logger.info(f"语音文件已保存: {output_path}")
        
        # 播放音频
        return await play_audio(str(output_path), cancel_event)
        
    except asyncio.CancelledError:
        logger.info("语音合成被取消")
        return False
    except Exception as e:
        logger.error(f"语音生成失败: {str(e)}")
        return False

async def play_audio(file_path: str, cancel_event: Optional[asyncio.Event] = None) -> bool:
    """播放音频文件
    
    Args:
        file_path: 音频文件路径
        cancel_event: 可选的取消事件，用于外部取消操作
        
    Returns:
        bool: 是否成功播放
    """
    try:
        if not os.path.exists(file_path):
            logger.error(f"音频文件不存在: {file_path}")
            return False
            
        # 初始化pygame mixer
        if not pygame.mixer.get_init():
            pygame.mixer.init()
        
        pygame.mixer.music.load(file_path)
        pygame.mixer.music.play()
        
        # 等待播放完成或取消
        while pygame.mixer.music.get_busy():
            if cancel_event and cancel_event.is_set():
                logger.info("音频播放被取消")
                pygame.mixer.music.stop()
                return False
            await asyncio.sleep(0.1)
        
        logger.info("音频播放完成")
        return True
        
    except asyncio.CancelledError:
        logger.info("音频播放被取消")
        pygame.mixer.music.stop()
        return False
    except Exception as e:
        logger.error(f"音频播放失败: {str(e)}")
        return False
    finally:
        # 清理资源
        try:
            pygame.mixer.music.stop()
            pygame.mixer.music.unload()
        except:
            pass

# 同步调用封装（方便在非异步环境中使用）
def speak(text: str, role: str = "默认", output_file: str = "output.mp3", 
          cancel_event: Optional[asyncio.Event] = None) -> bool:
    """同步方式调用语音合成
    
    Args:
        text: 要转换的文本内容
        role: 角色名称
        output_file: 输出音频文件路径
        cancel_event: 可选的取消事件，用于外部取消操作
        
    Returns:
        bool: 是否成功完成
    """
    try:
        return asyncio.run(text_to_speech(text, role, output_file, cancel_event))
    except KeyboardInterrupt:
        logger.info("用户中断了语音合成")
        return False
    except Exception as e:
        logger.error(f"同步调用失败: {str(e)}")
        return False

def get_available_roles() -> list:
    """获取所有可用的角色列表"""
    return list(ROLE_VOICE_MAP.keys())

def get_voice_for_role(role: str) -> str:
    """获取指定角色对应的音色"""
    return ROLE_VOICE_MAP.get(role, ROLE_VOICE_MAP["默认"])

def list_available_voices() -> list:
    """列出所有可用的音色"""
    return AVAILABLE_VOICES.copy()

if __name__ == "__main__":
    print("=== 角色TTS系统 ===")
    print(f"可用角色: {get_available_roles()}")
    print(f"可用音色数量: {len(list_available_voices())}")
    
    # 示例使用
    print("\n--- 开始语音合成示例 ---")
    
    # 创建取消事件（可选）
    cancel_event = asyncio.Event()
    
    try:
        speak("你好，我是你的管家，今天需要什么帮助？", role="管家")
        speak("嘿，朋友！我们一起玩游戏吧！", role="朋友")
        speak("同学们好，今天我们学习新的课程。", role="老师")
    except Exception as e:
        logger.error(f"主程序执行出错: {str(e)}")
    
    print("\n--- 语音合成完成 ---")