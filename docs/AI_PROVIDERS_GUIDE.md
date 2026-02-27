# AI Providers 页面使用指南

## 🎯 功能说明

AI Providers 页面提供了三个主要功能：

1. **API Key 配置** - 配置各个 AI 提供商的 API Key
2. **Roulette Playground** - 测试 Roulette AI 端点（随机选择后端）
3. **Multi AI Compare** - 并排比较多个 AI 提供商的响应

## 🔧 修复的问题

### 问题 1: 403 Forbidden 错误

**原因**: 没有配置任何 AI 提供商的 API Key

**解决方案**:
1. 在 AI Providers 页面配置至少一个提供商的 API Key
2. 或者在服务器端设置环境变量（见下方）

### 问题 2: 错误提示不友好

**修复内容**:
- ✅ 添加了友好的中文错误提示
- ✅ 区分不同的错误类型（未配置 Key、Key 无效等）
- ✅ 在页面顶部显示警告横幅（当没有配置 Key 时）
- ✅ 添加了示例提示词按钮
- ✅ 优化了界面布局和用户引导

## 🚀 使用步骤

### 方法 1: 通过 Web UI 配置（推荐）

1. 访问 http://161.118.140.1:<PORT>
2. 点击导航栏的 "AI Providers"
3. 在配置区域输入至少一个提供商的 API Key
4. 点击"保存 Key"
5. 在 Roulette Playground 测试

### 方法 2: 服务器端环境变量

在启动服务器前设置环境变量：

```bash
export COMMONSTACK_API_KEY="your-key-here"
export MOONSHOT_API_KEY="your-key-here"
export QINIU_API_KEY="your-key-here"
export ZHIPU_API_KEY="your-key-here"
export SILICONFLOW_API_KEY="your-key-here"
export STEPFUN_API_KEY="your-key-here"

python3 server.py
```

## 📝 支持的 AI 提供商

| 提供商 | 名称 | 获取 API Key |
|--------|------|-------------|
| CommonStack | commonstack | https://commonstack.ai |
| Moonshot | moonshot | https://platform.moonshot.cn |
| Qiniu | qiniu | https://portal.qiniu.com |
| Zhipu | zhipu | https://open.bigmodel.cn |
| SiliconFlow | siliconflow | https://siliconflow.cn |
| StepFun | stepfun | https://platform.stepfun.com |

## 🎰 Roulette AI 端点

### 端点地址
```
http://161.118.140.1:<PORT>/api/ai/roulette
```

### 使用示例

#### curl
```bash
curl -X POST http://161.118.140.1:<PORT>/api/ai/roulette/chat/completions \
  -H "Content-Type: application/json" \
  -d '{
    "messages": [{"role": "user", "content": "你好"}],
    "max_tokens": 500
  }'
```

#### Python (OpenAI SDK)
```python
from openai import OpenAI

client = OpenAI(
    base_url='http://161.118.140.1:<PORT>/api/ai/roulette',
    api_key='placeholder'
)

response = client.chat.completions.create(
    model='gpt-3.5-turbo',
    messages=[{'role': 'user', 'content': '你好'}]
)

print(response.choices[0].message.content)
```

#### Python (requests)
```python
import requests

response = requests.post(
    'http://161.118.140.1:<PORT>/api/ai/roulette/chat/completions',
    json={
        'messages': [{'role': 'user', 'content': '你好'}],
        'max_tokens': 500
    }
)

data = response.json()
print(data['choices'][0]['message']['content'])
print(f"使用的后端: {data['roulette_provider']}")
```

## 🐛 故障排除

### 错误: "未配置 API Key"

**解决**:
1. 在 Web UI 配置至少一个提供商的 API Key
2. 或在服务器端设置环境变量

### 错误: "API Key 无效"

**解决**:
1. 检查 API Key 是否正确
2. 确认 API Key 是否有效（未过期、有足够额度）
3. 访问提供商官网重新生成 Key

### 错误: "Connection refused"

**解决**:
```bash
cd /home/ubuntu/.openclaw/workspace/projects/motomap-marketplace
python3 server.py
```

## 💡 使用技巧

1. **配置多个提供商** - 提高可用性，避免单点故障
2. **使用 Multi AI Compare** - 比较不同 AI 的响应质量
3. **集成到 Agent** - 将 Roulette 端点配置为 OpenAI Base URL
4. **监控使用情况** - 响应中包含 `roulette_provider` 字段，显示使用的后端

## 🔗 相关链接

- **Web UI**: http://161.118.140.1:<PORT>
- **API 文档**: http://161.118.140.1:<PORT>/skill.md
- **AI Providers 页面**: http://161.118.140.1:3001/#ai-providers

## 📊 界面优化内容

### 新增功能
- ✅ 醒目的 Hero Banner，说明功能和优势
- ✅ API 端点展示区域，带一键复制功能
- ✅ 未配置 Key 时的警告横幅
- ✅ 示例提示词快捷按钮
- ✅ 清空对话按钮
- ✅ 中文界面和提示

### 改进的错误处理
- ✅ 区分 503（未配置）和 403（Key 无效）错误
- ✅ 友好的中文错误提示
- ✅ Toast 通知提示用户操作结果
- ✅ 在聊天界面直接显示错误信息

---

**🎉 现在 AI Providers 页面已经优化完成，提供了更好的用户体验和错误提示！**
