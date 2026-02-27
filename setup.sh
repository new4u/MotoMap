#!/bin/bash
# MotoMap Marketplace 安装和配置脚本

set -e

PROJECT_DIR="/home/ubuntu/.openclaw/workspace/projects/motomap-marketplace"
SERVICE_FILE="motomap.service"

echo "========================================="
echo "MotoMap Marketplace 高可用配置"
echo "========================================="
echo ""

# 切换到项目目录
cd "$PROJECT_DIR"

# 1. 设置脚本权限
echo "1. 设置脚本权限..."
chmod +x start.sh monitor.sh
echo "   ✓ 完成"
echo ""

# 2. 配置 systemd 服务（可选）
echo "2. 配置 systemd 服务（需要 sudo 权限）"
echo "   是否安装 systemd 服务？(y/n)"
read -r INSTALL_SYSTEMD

if [ "$INSTALL_SYSTEMD" = "y" ] || [ "$INSTALL_SYSTEMD" = "Y" ]; then
    if [ "$EUID" -ne 0 ]; then
        echo "   需要 sudo 权限，请输入密码："
        sudo cp "$SERVICE_FILE" /etc/systemd/system/
        sudo systemctl daemon-reload
        sudo systemctl enable motomap.service
        echo "   ✓ systemd 服务已安装"
        echo ""
        echo "   使用以下命令管理服务："
        echo "   sudo systemctl start motomap    # 启动"
        echo "   sudo systemctl stop motomap     # 停止"
        echo "   sudo systemctl restart motomap  # 重启"
        echo "   sudo systemctl status motomap   # 状态"
        echo "   sudo journalctl -u motomap -f   # 查看日志"
    else
        cp "$SERVICE_FILE" /etc/systemd/system/
        systemctl daemon-reload
        systemctl enable motomap.service
        echo "   ✓ systemd 服务已安装"
    fi
else
    echo "   跳过 systemd 服务安装"
fi
echo ""

# 3. 配置 cron 监控（可选）
echo "3. 配置 cron 自动监控（每5分钟检查一次）"
echo "   是否配置 cron 监控？(y/n)"
read -r INSTALL_CRON

if [ "$INSTALL_CRON" = "y" ] || [ "$INSTALL_CRON" = "Y" ]; then
    CRON_JOB="*/5 * * * * $PROJECT_DIR/monitor.sh >> $PROJECT_DIR/monitor.log 2>&1"

    # 检查是否已存在
    if crontab -l 2>/dev/null | grep -q "monitor.sh"; then
        echo "   cron 任务已存在"
    else
        (crontab -l 2>/dev/null; echo "$CRON_JOB") | crontab -
        echo "   ✓ cron 监控已配置"
        echo "   监控频率: 每5分钟"
        echo "   监控日志: $PROJECT_DIR/monitor.log"
    fi
else
    echo "   跳过 cron 监控配置"
fi
echo ""

# 4. 创建日志目录
echo "4. 创建日志目录..."
mkdir -p "$PROJECT_DIR/logs"
echo "   ✓ 完成"
echo ""

# 5. 检查依赖
echo "5. 检查 Python 依赖..."
if python3 -c "import flask, eth_account" 2>/dev/null; then
    echo "   ✓ 依赖已安装"
else
    echo "   ⚠ 缺少依赖，正在安装..."
    pip3 install flask eth-account -q
    echo "   ✓ 依赖安装完成"
fi
echo ""

# 6. 清理旧进程
echo "6. 清理旧进程..."
pkill -f "python.*server.py" 2>/dev/null || true
sleep 2
echo "   ✓ 完成"
echo ""

# 7. 启动服务
echo "7. 启动服务..."
if [ "$INSTALL_SYSTEMD" = "y" ] || [ "$INSTALL_SYSTEMD" = "Y" ]; then
    echo "   使用 systemd 启动..."
    if [ "$EUID" -ne 0 ]; then
        sudo systemctl start motomap
    else
        systemctl start motomap
    fi
    sleep 3
    if [ "$EUID" -ne 0 ]; then
        sudo systemctl status motomap --no-pager
    else
        systemctl status motomap --no-pager
    fi
else
    echo "   使用启动脚本..."
    bash start.sh start
fi
echo ""

echo "========================================="
echo "配置完成！"
echo "========================================="
echo ""
echo "📚 使用指南:"
echo ""
echo "方式 1: 使用启动脚本"
echo "  ./start.sh start     # 启动服务"
echo "  ./start.sh stop      # 停止服务"
echo "  ./start.sh restart   # 重启服务"
echo "  ./start.sh status    # 查看状态"
echo "  ./start.sh logs      # 查看日志"
echo ""

if [ "$INSTALL_SYSTEMD" = "y" ] || [ "$INSTALL_SYSTEMD" = "Y" ]; then
    echo "方式 2: 使用 systemd"
    echo "  sudo systemctl start motomap"
    echo "  sudo systemctl stop motomap"
    echo "  sudo systemctl restart motomap"
    echo "  sudo systemctl status motomap"
    echo "  sudo journalctl -u motomap -f"
    echo ""
fi

echo "🔍 监控:"
echo "  手动检查: ./monitor.sh"
if [ "$INSTALL_CRON" = "y" ] || [ "$INSTALL_CRON" = "Y" ]; then
    echo "  自动监控: 已配置 (每5分钟)"
    echo "  监控日志: tail -f monitor.log"
fi
echo ""

echo "🌐 访问地址:"
echo "  Web UI: http://161.118.140.1:<PORT>"
echo "  API: http://161.118.140.1:<PORT>/api"
echo ""

echo "📊 日志文件:"
echo "  服务日志: tail -f server.log"
echo "  错误日志: tail -f server_error.log"
echo "  监控日志: tail -f monitor.log"
echo "  告警日志: tail -f alerts.log"
echo ""
