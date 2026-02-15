# 天道 AI OpenAI 兼容代理服务器

将天道 AI 服务转换为 OpenAI 兼容 API，支持接入 New API (one-api/new-api) 等中转管理平台。

## ✨ 特性

- 🔄 **OpenAI 兼容** - 完全兼容 OpenAI API 格式
- 🚀 **New API 支持** - 可直接接入 one-api/new-api 等平台
- 📦 **模型同步** - 自动同步云端模型，移除失效模型
- 🔐 **安全配置** - 支持环境变量和 .env 文件配置
- ⚡ **会话池** - 支持并发请求和等待队列
- 📝 **结构化日志** - 彩色控制台输出 + 文件日志
- 🖼️ **多模态** - 支持图片输入（base64/URL）

## 🚀 快速开始

### 1. 安装依赖

```bash
pip install fastapi uvicorn pydantic httpx
```

### 2. 配置账号

```bash
cp .env.example .env
```

编辑 `.env` 文件：

```env
TIANDAO_ACCOUNT=your_email@example.com
TIANDAO_PASSWORD=your_password
API_KEYS=sk-key1,sk-key2
```

### 3. 启动服务

```bash
python main.py
```

## 📡 API 端点

| 端点 | 方法 | 说明 |
|------|------|------|
| `/v1/chat/completions` | POST | 聊天完成（支持流式） |
| `/v1/models` | GET | 获取模型列表 |
| `/v1/models/refresh` | POST | 刷新模型列表 |
| `/v1/sessions/status` | GET | 会话池状态 |

## 🔧 接入 New API

- **类型**: OpenAI
- **Base URL**: `http://your-server:8000/v1`
- **API Key**: `.env` 中设置的 `API_KEYS`

## 📁 项目结构

```
├── main.py           # 启动入口
├── openai_proxy.py   # OpenAI 兼容代理服务器
├── tiandao_api.py    # 天道 API 客户端
├── config.py         # 配置管理
├── logger.py         # 日志模块
├── .env              # 配置文件（需创建）
├── .env.example      # 配置示例
└── .tiandao_*.json   # 缓存文件（自动生成）
```

## ⚙️ 配置说明

| 配置项 | 说明 | 默认值 |
|--------|------|--------|
| `TIANDAO_ACCOUNT` | 天道账号 | 必填 |
| `TIANDAO_PASSWORD` | 天道密码 | 必填 |
| `API_KEYS` | API 密钥（逗号分隔） | 空（不验证） |
| `HOST` | 监听地址 | 0.0.0.0 |
| `PORT` | 监听端口 | 8000 |
| `SESSION_PREFIX` | 会话名称前缀 | openai_proxy |
| `MAX_SESSIONS` | 最大并发会话数 | 10 |
| `LOG_LEVEL` | 日志级别 | INFO |

## 📝 使用示例

### Python (OpenAI SDK)

```python
from openai import OpenAI

client = OpenAI(
    base_url="http://localhost:8000/v1",
    api_key="sk-your-key"
)

response = client.chat.completions.create(
    model="gpt-5-chat",
    messages=[{"role": "user", "content": "你好"}],
    stream=True
)

for chunk in response:
    print(chunk.choices[0].delta.content or "", end="")
```

### cURL

```bash
curl http://localhost:8000/v1/chat/completions \
  -H "Authorization: Bearer sk-your-key" \
  -H "Content-Type: application/json" \
  -d '{
    "model": "gpt-5-chat",
    "messages": [{"role": "user", "content": "你好"}]
  }'
```

## 📄 License

MIT
