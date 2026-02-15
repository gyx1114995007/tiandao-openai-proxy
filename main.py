"""
天道 AI OpenAI 兼容代理服务器
启动入口

配置方式（优先级从高到低）：
1. 直接修改下方配置
2. 创建 .env 文件（推荐，参考 .env.example）
3. 设置环境变量
"""
from openai_proxy import run_server

# ==================== 配置区域（可选） ====================

# 天道账号配置（留空则从 .env 或环境变量读取）
ACCOUNT = ""
PASSWORD = ""

# API 密钥验证（None 表示不验证）
API_KEYS = None

# 服务器配置
HOST = ""
PORT = 0

# 会话配置
SESSION_PREFIX = ""
MAX_SESSIONS = 0

# 日志配置
LOG_LEVEL = ""
LOG_FILE = ""

# ==================== 启动服务器 ====================

if __name__ == "__main__":
    run_server(
        account=ACCOUNT or None,
        password=PASSWORD or None,
        host=HOST or None,
        port=PORT or None,
        api_keys=API_KEYS,
        session_prefix=SESSION_PREFIX or None,
        max_sessions=MAX_SESSIONS or None,
        log_level=LOG_LEVEL or None,
        log_file=LOG_FILE or None,
    )
