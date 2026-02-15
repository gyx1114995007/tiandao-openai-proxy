"""
日志模块
提供结构化日志功能
"""
import logging
import sys
from datetime import datetime
from typing import Optional
from pathlib import Path


class ColoredFormatter(logging.Formatter):
    """带颜色的日志格式化器"""
    
    COLORS = {
        "DEBUG": "\033[36m",     # 青色
        "INFO": "\033[32m",      # 绿色
        "WARNING": "\033[33m",   # 黄色
        "ERROR": "\033[31m",     # 红色
        "CRITICAL": "\033[35m",  # 紫色
    }
    RESET = "\033[0m"
    
    def format(self, record):
        color = self.COLORS.get(record.levelname, "")
        record.levelname_colored = f"{color}{record.levelname:8}{self.RESET}"
        return super().format(record)


class RequestLogger:
    """请求日志记录器"""
    
    def __init__(self, logger: logging.Logger):
        self.logger = logger
    
    def log_request(
        self,
        method: str,
        path: str,
        model: Optional[str] = None,
        stream: bool = False,
        client_ip: Optional[str] = None,
    ):
        """记录请求"""
        extra = {
            "method": method,
            "path": path,
            "model": model or "-",
            "stream": "stream" if stream else "sync",
            "client_ip": client_ip or "-",
        }
        self.logger.info(
            f"→ {method} {path} | model={model or '-'} | {extra['stream']} | ip={extra['client_ip']}",
            extra=extra,
        )
    
    def log_response(
        self,
        status_code: int,
        duration_ms: float,
        tokens: Optional[int] = None,
        error: Optional[str] = None,
    ):
        """记录响应"""
        if error:
            self.logger.error(
                f"← {status_code} | {duration_ms:.0f}ms | error={error}",
            )
        else:
            self.logger.info(
                f"← {status_code} | {duration_ms:.0f}ms | tokens={tokens or '-'}",
            )
    
    def log_session_pool(self, action: str, session_id: int, model: str, pool_status: dict):
        """记录会话池操作"""
        self.logger.debug(
            f"🔄 Session {action}: id={session_id} model={model} | "
            f"pool: {pool_status['in_use']}/{pool_status['total']} in use"
        )
    
    def log_model_sync(self, total: int, added: int, removed: int):
        """记录模型同步"""
        if added or removed:
            self.logger.info(f"📦 Models synced: total={total} +{added} -{removed}")
        else:
            self.logger.debug(f"📦 Models synced: total={total} (no changes)")


def setup_logger(
    name: str = "openai_proxy",
    level: str = "INFO",
    log_file: Optional[str] = None,
) -> logging.Logger:
    """
    设置日志记录器
    
    Args:
        name: 日志记录器名称
        level: 日志级别
        log_file: 日志文件路径（可选）
    
    Returns:
        配置好的日志记录器
    """
    logger = logging.getLogger(name)
    logger.setLevel(getattr(logging, level.upper(), logging.INFO))
    logger.handlers.clear()
    
    # 控制台处理器（带颜色）
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(logging.DEBUG)
    console_format = ColoredFormatter(
        "%(asctime)s │ %(levelname_colored)s │ %(message)s",
        datefmt="%H:%M:%S",
    )
    console_handler.setFormatter(console_format)
    logger.addHandler(console_handler)
    
    # 文件处理器（如果指定）
    if log_file:
        file_path = Path(log_file)
        file_path.parent.mkdir(parents=True, exist_ok=True)
        file_handler = logging.FileHandler(log_file, encoding="utf-8")
        file_handler.setLevel(logging.DEBUG)
        file_format = logging.Formatter(
            "%(asctime)s | %(levelname)-8s | %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )
        file_handler.setFormatter(file_format)
        logger.addHandler(file_handler)
    
    return logger


# 全局日志实例
logger = setup_logger()
request_logger = RequestLogger(logger)
