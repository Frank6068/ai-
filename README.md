# 双AI对话应用

通义千问 & DeepSeek — 两个AI模型进行交替哲学辩论或深度对话的Streamlit应用。

## 快速开始

### 1. 安装依赖

```bash
cd dual-ai-chat
pip install -r requirements.txt
```

### 2. 配置 API Key

**方式一：环境变量（推荐）**

```bash
# Windows PowerShell
$env:QWEN_API_KEY="你的DashScope API Key"
$env:DEEPSEEK_API_KEY="你的DeepSeek API Key"

# Windows CMD
set QWEN_API_KEY=你的DashScope API Key
set DEEPSEEK_API_KEY=你的DeepSeek API Key

# macOS / Linux
export QWEN_API_KEY="你的DashScope API Key"
export DEEPSEEK_API_KEY="你的DeepSeek API Key"
```

**方式二：config.json**

编辑项目目录下的 `config.json`，将 `your-dashscope-api-key-here` 和 `your-deepseek-api-key-here` 替换为真实的 API Key。

> 环境变量优先级高于 config.json。如果同时设置了两者，以环境变量为准。

### 3. 自定义 API 地址和模型（可选）

所有配置均支持环境变量或 config.json：

| 配置项 | 环境变量 | config.json 字段 | 默认值 |
|--------|---------|-----------------|--------|
| 通义千问 API Key | `QWEN_API_KEY` | `qwen.api_key` | — |
| 通义千问 API 地址 | `QWEN_BASE_URL` | `qwen.base_url` | `https://dashscope.aliyuncs.com/compatible-mode/v1` |
| 通义千问 模型名 | `QWEN_MODEL` | `qwen.model` | `qwen-plus` |
| DeepSeek API Key | `DEEPSEEK_API_KEY` | `deepseek.api_key` | — |
| DeepSeek API 地址 | `DEEPSEEK_BASE_URL` | `deepseek.base_url` | `https://api.deepseek.com` |
| DeepSeek 模型名 | `DEEPSEEK_MODEL` | `deepseek.model` | `deepseek-chat` |

### 4. 启动应用

```bash
streamlit run app.py
```

浏览器会自动打开 `http://localhost:8501`。

## 使用说明

1. **启动对话**：在底部输入框输入开场话题，点击「发送」；或点击「🎲 随机话题」让AI自动生成一个哲学话题。
2. **旁观对话**：两个AI将自动交替发言，每条消息以打字机效果流式输出。左侧气泡为通义千问（Q），右侧气泡为DeepSeek（D）。
3. **插入消息**：在对话进行中，随时在输入框输入内容并点击「发送」，你的消息将作为下一轮对话的上下文。
4. **调整轮数**：左侧边栏可以调整最大对话轮数（2-50轮，默认20轮）。
5. **自动结束**：当任一AI说出「我们今天就聊到这里」时，对话自动终止。
6. **重置**：点击「🔄 重置」清空对话历史。

## API Key 获取

- **通义千问（DashScope）**：前往 [阿里云 DashScope 控制台](https://dashscope.console.aliyun.com/) 创建 API Key
- **DeepSeek**：前往 [DeepSeek 开发者平台](https://platform.deepseek.com/) 创建 API Key
