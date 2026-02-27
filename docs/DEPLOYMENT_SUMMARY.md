# MotoMap Marketplace 高可用部署总结

## ✅ 已完成的工作

### 1. 服务启动成功
- 服务已在端口 3001 正常运行
- PID: 445755
- 访问地址: http://161.118.140.1:3001

### 2. 创建的高可用脚本

#### 快速启动脚本 (推荐使用)
```bash
./quick-start.sh
```
- 简单可靠
- 自动清理旧进程
- 显示启动状态

#### 完整管理脚本
```bash
./start.sh {start|stop|restart|status|logs|health}
```
- 完整的进程管理
- 健康检查
- 日志轮转

#### 诊断工具
```bash
./diagnose.sh
```
- 检查端口占用
- 检查进程状态
- 检查依赖
- 提供解决方案

#### 监控脚本
```bash
./monitor.sh
```
- 自动健康检查
- 自动重启失败服务
- 告警通知

### 3. Systemd 服务配置
文件: `motomap.service`
- 自动重启
- 开机自启
- 日志管理

安装方法:
```bash
sudo cp motomap.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable motomap
sudo systemctl start motomap
```

### 4. 一键安装脚本
```bash
./setup.sh
```
- 配置所有脚本权限
- 安装 systemd 服务（可选）
- 配置 cron 监控（可选）
- 检查依赖
- 启动服务

## 🚀 快速使用指南

### 启动服务
```bash
./quick-start.sh
```

### 停止服务
```bash
pkill -f 'python.*server.py'
```

### 查看状态
```bash
./start.sh status
```

### 查看日志
```bash
tail -f server.log
```

### 诊断问题
```bash
./diagnose.sh
```

## 🔧 高可用特性

### 1. 自动重启
- Systemd 配置了 `Restart=always`
- 服务崩溃后 10 秒自动重启
- 5 分钟内最多重启 5 次

### 2. 健康检查
- 监控脚本每 5 分钟检查一次
- HTTP 健康检查端点: `/api/trial`
- 自动重启失败服务

### 3. 日志管理
- 自动日志轮转（超过 10MB）
- 保留最近 5 个日志文件
- 分离标准输出和错误日志

### 4. 端口重用
- 修复了 "Address already in use" 问题
- 设置 SO_REUSEADDR 和 SO_REUSEPORT
- 优雅关闭和重启

## 📊 监控和告警

### Cron 自动监控
添加到 crontab:
```bash
*/5 * * * * /home/ubuntu/.openclaw/workspace/projects/motomap-marketplace/monitor.sh >> /home/ubuntu/.openclaw/workspace/projects/motomap-marketplace/monitor.log 2>&1
```

### 告警日志
```bash
tail -f alerts.log
```

## 🐛 故障排除

### 问题 1: 端口被占用
```bash
# 查看占用进程
lsof -ti:<PORT>

# 杀死进程
kill -9 $(lsof -ti:<PORT>)

# 重启服务
./quick-start.sh
```

### 问题 2: 服务无响应
```bash
# 运行诊断
./diagnose.sh

# 查看错误日志
tail -50 server_error.log

# 强制重启
pkill -9 -f 'python.*server.py'
./quick-start.sh
```

### 问题 3: 依赖缺失
```bash
# 激活虚拟环境
source venv/bin/activate

# 安装依赖
pip install flask eth-account werkzeug
```

## 📁 文件说明

| 文件 | 说明 |
|------|------|
| `quick-start.sh` | 快速启动脚本（推荐） |
| `start.sh` | 完整管理脚本 |
| `monitor.sh` | 监控和自动恢复 |
| `diagnose.sh` | 诊断工具 |
| `setup.sh` | 一键安装配置 |
| `motomap.service` | Systemd 服务文件 |
| `server.pid` | 进程 PID 文件 |
| `server.log` | 服务日志 |
| `server_error.log` | 错误日志 |
| `monitor.log` | 监控日志 |
| `alerts.log` | 告警日志 |

## 🎯 下一步计划

根据用户的新需求，需要：

1. **集成 one-part repository**
   - GitHub: https://github.com/9293184/one-part
   - 实时显示 AI 服务可用性
   - 可视化供应商和模型关系

2. **创建 PayFlow 页面**
   - 使用力导向图展示 AI 供应商
   - 实时监控延迟和可用性
   - 轮盘测试功能

3. **不再使用 Base URL 方式**
   - 改为直接展示服务状态
   - 提供可视化监控界面

---

**当前服务状态**: ✅ 运行中
**PID**: 445755
**访问地址**: http://161.118.140.1:3001
