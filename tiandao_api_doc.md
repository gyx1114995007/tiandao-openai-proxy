# 天道 AI 平台 API 文档

## 📋 概览

| 项目 | 值 |
|------|-----|
| **Base URL** | `https://ai.ysfem.cn` |
| **版本** | `2.16.0` |
| **服务端** | `goamzai-pro/2.16.0` |
| **认证方式** | JWT Bearer Token |

---

## 🔐 认证说明

### 请求头

```http
Authorization: <JWT_TOKEN>
X-APP-VERSION: 2.16.0
Content-Type: application/json
```

### JWT Token 结构

```json
{
  "userId": 797,
  "sign": "签名",
  "role": "user",
  "exp": 1772359740,
  "iat": 1769681340
}
```

Token 有效期约 **31 天**。

---

## 📝 统一响应格式

```json
{
  "code": 0,      // 0=成功，非0=失败
  "data": {},     // 响应数据
  "msg": ""       // 错误信息
}
```

---

## 📚 API 接口列表

### 1. 用户登录

```
POST /api/user/login
```

**请求参数**

```json
{
  "account": "邮箱或手机号",
  "password": "密码",
  "agreement": true,
  "code": "",
  "captcha": "",
  "captchaId": "",
  "invite": ""
}
```

**响应**

```json
{
  "code": 0,
  "data": {
    "token": "JWT_TOKEN",
    "email": "example@qq.com",
    "phone": "18888888888",
    "role": "user",
    "registerTime": "2025-02-08 17:35:23"
  }
}
```

---

### 2. 获取用户信息

```
GET /api/user/info
```

**响应**

```json
{
  "code": 0,
  "data": {
    "id": 797,
    "nickname": "用户昵称",
    "email": "example@qq.com",
    "phone": "18888888888",
    "avatar": "b1",
    "hasPassword": true,
    "customAvatar": true,
    "oauthList": []
  }
}
```

---

### 3. 获取用户套餐/积分

```
GET /api/user_plan?page={page}
```

**响应**

```json
{
  "code": 0,
  "data": {
    "page": 1,
    "size": 10,
    "total": 12,
    "pages": 2,
    "records": [
      {
        "id": 8666,
        "name": "💎天道AI终身会员",
        "total": 99999999,
        "use": 0,
        "usable": 99999999,
        "eachDay": true,
        "isExpire": false,
        "expire": "2299-09-04 19:47:59"
      }
    ]
  }
}
```

---

### 4. 获取模型列表

```
GET /api/chat/tmpl
```

**响应**

```json
{
  "code": 0,
  "data": {
    "defModel": "gpt-5-chat",
    "mFileCount": 5,
    "mFileSize": 10,
    "models": [
      {
        "label": "GT-5-chat",
        "value": "gpt-5-chat",
        "attr": {
          "icon": "图标URL",
          "integral": "1积分",
          "multimodal": true
        }
      }
    ]
  }
}
```

**可用模型**

| 厂商 | 模型 | 积分 |
|------|------|------|
| OpenAI | gpt-5-chat, gpt-5.1, gpt-4o 等 | 1 |
| Google | gemini-2.5-flash, gemini-3-pro-preview | 1 |
| Anthropic | claude-sonnet-4-5-20250929 | 1 |
| xAI | grok-3, grok-4 | 1 |
| DeepSeek | deepseek-chat, deepseek-reasoner | 1 |
| 智谱 | glm-4-air, glm-4.5 | 1 |
| 月之暗面 | moonshot-v1-8k/32k/128k, kimi-k2 | 1 |
| 图像生成 | gpt-4o-image | 500,000 |
| 视频生成 | sora_video2 系列 | 500,000 |

---

### 5. 会话管理

#### 5.1 获取会话列表

```
GET /api/chat/session?page={page}
```

#### 5.2 创建新会话

```
POST /api/chat/session
```

**请求参数**

```json
{
  "model": "claude-sonnet-4-5-20250929",
  "plugins": [],
  "mcp": []
}
```

#### 5.3 创建带 MCP 的会话

```
POST /api/chat/session
```

**请求参数**

```json
{
  "model": "claude-sonnet-4-5-20250929",
  "plugins": [],
  "mcp": [
    "http://localhost:3000/mcp",
    "http://example.com/mcp"
  ]
}
```

> ⚠️ **MCP 格式**: `mcp` 字段是 **字符串数组**，每个元素是 MCP 服务器的 URL

**响应**

```json
{
  "code": 0,
  "data": {
    "id": 47747,
    "name": "新对话",
    "model": "claude-sonnet-4-5-20250929",
    "maxToken": 0,
    "contextCount": 10,
    "temperature": 0.7,
    "prompt": "系统提示词",
    "mcp": ["http://localhost:3000/mcp"],
    "plugins": []
  }
}
```

#### 5.4 更新会话配置

```
PUT /api/chat/session/{sessionId}
```

**请求参数**（完整会话对象）

```json
{
  "id": 47747,
  "name": "新对话",
  "model": "claude-sonnet-4-5-20250929",
  "maxToken": 0,
  "contextCount": 0,
  "temperature": 0.7,
  "prompt": "自定义提示词",
  "mcp": ["http://localhost:3000/mcp"],
  "plugins": []
}
```

#### 5.5 删除会话

```
DELETE /api/chat/session/{sessionId}
```

#### 5.6 批量删除会话

```
DELETE /api/chat/session/batch?ids[]={id1}&ids[]={id2}
```

---

### 6. 聊天记录

```
GET /api/chat/record/{sessionId}?page={page}
```

---

### 7. 聊天补全（核心接口）

```
POST /api/chat/completions
```

**请求头**

```http
Authorization: <JWT_TOKEN>
X-APP-VERSION: 2.16.0
Content-Type: application/json
Accept: text/event-stream
```

**请求参数**

```json
{
  "text": "你好",
  "sessionId": 47749,
  "files": []
}
```

**SSE 响应格式**

```
data: {"id":"任务ID","type":"string","data":"文本片段","code":0}
data: {"id":"任务ID","type":"string","data":"文本片段","code":0}
...
data: {"id":"任务ID","type":"object","data":{消息详情},"code":0}
data: [DONE]
```

**事件类型**

| type | 说明 |
|------|------|
| `string` | 文本流片段 |
| `object` | 完整消息（含统计） |
| `[DONE]` | 结束标记 |

**完整消息字段**

```json
{
  "id": 327120,
  "sessionId": 47776,
  "userText": "你好",
  "aiText": "完整回复...",
  "model": "claude-sonnet-4-5-20250929",
  "promptTokens": 217,
  "completionTokens": 123,
  "useTokens": 340,
  "deductCount": 1
}
```

---

## 🔌 Plugins 插件配置

### 当前状态

⚠️ **平台应用/插件功能当前已关闭**

调用 `/api/app` 返回：`{"code": 1, "msg": "应用功能已关闭"}`

### 会话中的插件相关字段

| 字段 | 类型 | 说明 |
|------|------|------|
| `plugins` | array | 平台插件列表（字符串数组） |
| `localPlugins` | array/null | 本地插件（前端存储，服务端不保存） |
| `useAppId` | int | 关联的应用ID，0=不使用 |

### 配置格式

`plugins` 是一个 **字符串数组**：

```json
{
  "plugins": ["plugin_name_1", "plugin_name_2"],
  "localPlugins": null,
  "useAppId": 0
}
```

### 注意事项

1. **平台插件功能当前关闭**，`plugins` 字段可能无实际效果
2. `localPlugins` 是前端本地存储字段，服务端不会保存
3. 当平台开放插件功能后，可能需要从 `/api/app` 获取可用插件列表

---

## 🔗 MCP 配置说明

### 什么是 MCP

MCP (Model Context Protocol) 是一种让 AI 模型调用外部工具的协议。

### 配置格式

`mcp` 是一个 **URL 字符串数组**：

```json
{
  "mcp": [
    "http://localhost:3000/mcp",
    "http://example.com/mcp",
    "https://your-mcp-server.com/sse"
  ]
}
```

### 使用方式

**方式1: 创建会话时指定**

```json
POST /api/chat/session
{
  "model": "claude-sonnet-4-5-20250929",
  "plugins": [],
  "mcp": ["http://localhost:3000/mcp"]
}
```

**方式2: 更新现有会话**

```json
PUT /api/chat/session/{id}
{
  ...会话其他字段,
  "mcp": ["http://localhost:3000/mcp"]
}
```

**方式3: 同时使用 Plugins 和 MCP**

```json
POST /api/chat/session
{
  "model": "gpt-5-chat",
  "plugins": ["web_search"],
  "mcp": ["http://localhost:3000/mcp"]
}
```

### 注意事项

1. MCP URL 必须是可访问的 SSE 端点
2. 建议使用支持 MCP 的模型（如 Claude 系列）
3. 多个 MCP 服务器可以同时配置

---

## 🔧 会话配置参数

| 参数 | 类型 | 默认值 | 说明 |
|------|------|--------|------|
| model | string | - | 模型ID |
| maxToken | int | 0 | 最大输出token，0=默认 |
| contextCount | int | 10 | 上下文消息数，0=无限制 |
| temperature | float | 0.7 | 温度 0-1 |
| presencePenalty | float | 0 | 存在惩罚 |
| frequencyPenalty | float | 0 | 频率惩罚 |
| prompt | string | - | 系统提示词 |
| plugins | array | [] | 插件列表 |
| mcp | array | [] | MCP 服务器 URL 列表 |

---

## 🔗 快速参考

| 功能 | 方法 | 接口 |
|------|------|------|
| 登录 | POST | `/api/user/login` |
| 用户信息 | GET | `/api/user/info` |
| 用户套餐 | GET | `/api/user_plan?page=1` |
| 模型列表 | GET | `/api/chat/tmpl` |
| 会话列表 | GET | `/api/chat/session?page=1` |
| 创建会话 | POST | `/api/chat/session` |
| 更新会话 | PUT | `/api/chat/session/{id}` |
| 删除会话 | DELETE | `/api/chat/session/{id}` |
| 批量删除 | DELETE | `/api/chat/session/batch?ids[]=...` |
| 聊天记录 | GET | `/api/chat/record/{sessionId}?page=1` |
| 发送消息 | POST | `/api/chat/completions` |

---

## ⚠️ 注意事项

1. **合规提示词**: 平台会自动注入合规系统提示词
2. **Token 有效期**: JWT Token 有效期约 31 天
3. **积分消耗**: 大部分模型 1 积分/次
4. **文件限制**: 最多 5 个文件，单文件最大 10MB
5. **流式响应**: 聊天接口使用 SSE 流式返回
