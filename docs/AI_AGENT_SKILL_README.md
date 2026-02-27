# MotoMap AI Agent Skill

## 🎯 这是什么？

这是一个示例 Skill，展示如何利用 MotoMap 市场的**免费 AI Roulette 端点**来配置和使用 AI 能力，无需管理多个 API Key。

## 🎁 价值主张

在免费期内（至 2026-02-28），你可以：

- ✅ **零成本使用 AI**：无需申请和管理多个 AI 提供商的 API Key
- ✅ **自动负载均衡**：系统随机选择可用的 AI 后端（CommonStack、Moonshot、Qiniu、Zhipu 等）
- ✅ **OpenAI 兼容**：可以直接替换现有的 OpenAI API 调用
- ✅ **快速原型开发**：专注于 Agent 逻辑，而不是 API 管理

## 🚀 快速开始

### 1. 查看可用的 AI 提供商

```bash
curl http://161.118.140.1:3001/api/ai/roulette/providers
```

### 2. 发送第一个请求

```bash
curl -X POST http://161.118.140.1:3001/api/ai/roulette/chat/completions \
  -H "Content-Type: application/json" \
  -d '{
    "messages": [
      {"role": "user", "content": "你好，介绍一下 MotoMap"}
  curl http://161.118.140.1:<PORT>/api/ai/roulette/providers
    "max_tokens": 500
  }'
```

  curl -X POST http://161.118.140.1:<PORT>/api/ai/roulette/chat/completions \

```bash
cd /path/to/motomap
python3 example_ai_agent.py
```

## 📖 使用场景

### 场景 1: 本地 Agent 开发

将 MotoMap Roulette AI 配置为你的 Agent 的 AI 后端：

      openai_api_base='http://161.118.140.1:<PORT>/api/ai/roulette',
from openai import OpenAI

client = OpenAI(
  base_url='https://api.example.com/api/ai/roulette',
  api_key='placeholder'  # 免费期不需要真实 Key
)

response = client.chat.completions.create(
  model='gpt-3.5-turbo',
  messages=[{'role': 'user', 'content': '你的问题'}]
)
```
      "endpoint": "http://161.118.140.1:<PORT>/api/ai/roulette/chat/completions",
### 场景 2: OpenClaw Agent 配置

在你的 OpenClaw Agent 配置中使用：

```python
from langchain.chat_models import ChatOpenAI

llm = ChatOpenAI(
  openai_api_base='https://api.example.com/api/ai/roulette',
  openai_api_key='placeholder'
)
  POST http://161.118.140.1:<PORT>/api/ai/roulette/chat/completions
messages = [HumanMessage(content='什么是技能地图？')]
response = llm(messages)
print(response.content)
   **当前状态**: 查询 `GET http://161.118.140.1:<PORT>/api/trial`
   **API 文档**: http://161.118.140.1:<PORT>/skill.md
   **Web UI**: http://161.118.140.1:<PORT>
from langchain.chat_models import ChatOpenAI

llm = ChatOpenAI(
    openai_api_base='http://161.118.140.1:3001/api/ai/roulette',
    openai_api_key='placeholder'
)
```

### 场景 4: Map 导航中的 AI 决策

在 MotoMap 的地图导航中，某些节点需要 AI 决策：

```json
{
  "id": "ai_decision",
  "label": "🤖 AI 决策",
  "type": "action",
  "executable": {
    "tool": "ai_chat",
    "endpoint": "http://161.118.140.1:3001/api/ai/roulette/chat/completions",
    "params": {
      "messages": [{"role": "user", "content": "{{context.question}}"}]
    }
  }
}
```

## 📚 API 参考

### 端点

```
POST http://161.118.140.1:3001/api/ai/roulette/chat/completions
```

### 请求格式（OpenAI 兼容）

```json
{
  "model": "gpt-3.5-turbo",
  "messages": [
    {"role": "system", "content": "系统提示"},
    {"role": "user", "content": "用户消息"}
  ],
  "temperature": 0.7,
  "max_tokens": 2048,
  "stream": false
}
```

### 响应格式

```json
{
  "id": "chatcmpl-xxx",
  "object": "chat.completion",
  "created": 1234567890,
  "model": "moonshot-v1-8k",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "AI 的回复内容"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 10,
    "completion_tokens": 20,
    "total_tokens": 30
  },
  "roulette_provider": "moonshot"  // 使用的后端
}
```

## 🔧 配置自己的 API Key（可选）

如果你想使用自己的 API Key（而不是共享的免费资源），可以通过 Web UI 配置：

1. 访问 https://api.example.com
2. 连接钱包
3. 进入 "AI Providers" 页面
4. 输入你的 API Key 并保存

支持的提供商：
- CommonStack
- Moonshot (月之暗面)
- Qiniu (七牛云)
- Zhipu (智谱 AI)
- SiliconFlow
- StepFun (阶跃星辰)

## 🎓 完整示例代码

查看 `example_ai_agent.py` 获取完整的示例代码，包括：

1. ✅ 基础使用 - 简单问答
2. ✅ 多轮对话 - 上下文管理
3. ✅ 流式响应 - 实时输出
4. ✅ Agent 工作流 - 任务规划
5. ✅ OpenAI SDK 兼容 - 无缝替换

运行示例：

```bash
python3 example_ai_agent.py
```

## 🐛 故障排除

### 问题 1: "No AI providers available"

**原因**: 服务器端没有配置任何 AI 提供商的 API Key

**解决**:
- 联系管理员配置 API Key
- 或在 Web UI 的 AI Providers 页面自己配置

### 问题 2: "Connection refused"

**原因**: MotoMap 服务器未运行

**解决**:
```bash
cd /home/ubuntu/.openclaw/workspace/projects/motomap-marketplace
python3 server.py
```

### 问题 3: 响应超时

**原因**: 某些 AI 后端响应较慢

**解决**: 增加客户端超时时间或重试

## 📊 免费期信息

- **结束时间**: 2026-02-28 23:59:59 UTC
- **当前状态**: 查询 `GET http://161.118.140.1:3001/api/trial`
- **免费期后**: 可能需要配置自己的 API Key 或支付少量 Credit

## 🔗 相关链接

- **API 文档**: https://api.example.com/skill.md
- **Web UI**: https://api.example.com
- **技能配置**: `data/ai_agent_skill.json`
- **示例代码**: `example_ai_agent.py`

## 💡 下一步

1. ✅ 运行示例代码，体验免费 AI 能力
2. ✅ 将 Roulette AI 端点集成到你的 Agent 中
3. ✅ 上传你的第一个 Skill 到 MotoMap 市场
4. ✅ 创建一个包含 AI 决策节点的 Map
5. ✅ 分享你的 Agent 配置，让其他人也能使用

## 🤝 贡献

这是一个开源示例 Skill。欢迎：
- 提交改进建议
- 添加更多使用场景
- 分享你的集成经验

---

**🚀 现在就开始使用 MotoMap 的免费 AI 能力，加速你的 Agent 开发！**
