# systemd 部署

Linux 生产部署用的 systemd service 文件。

## 文件

- `chuanyi-backend.service` —— ChuanYi 后端（uvicorn workers=4）
- `chuanyi-frontend.service` —— 前端 Console（vite preview serve dist/）

## 部署步骤

> 💡 **推荐：直接用 `scripts/linux-install.sh`**，安装末尾会问你「是否注册为 systemd 自启动服务」，选是后下面这些步骤自动完成。
>
> 下面是手动步骤，适合需要精细控制的场景。

假设你把项目装在 `/opt/chuanyi/`（如果是别的路径，编辑 service 文件里的 `WorkingDirectory` 和 `ExecStart`）。

```bash
# 1. 拷源码到 /opt/chuanyi
sudo cp -r <你的本地项目> /opt/chuanyi
sudo chown -R chuanyi:chuanyi /opt/chuanyi

# 2. 创建专用用户
sudo useradd -r -s /sbin/nologin chuanyi

# 3. 装依赖（Linux 专用入口，装到 venv/py_venv_linux/）
cd /opt/chuanyi
sudo -u chuanyi bash scripts/linux-install.sh --build

# 4. 把 service 文件拷到 systemd 目录
sudo cp deploy/systemd/chuanyi-backend.service /etc/systemd/system/
sudo cp deploy/systemd/chuanyi-frontend.service /etc/systemd/system/

# 5. 启用 + 启动
sudo systemctl daemon-reload
sudo systemctl enable --now chuanyi-backend chuanyi-frontend

# 6. 看状态 / 日志
sudo systemctl status chuanyi-backend
sudo journalctl -u chuanyi-backend -f
```

## 生产建议

**前端**：vite preview 不适合高并发生产场景。建议改用 nginx：

```nginx
server {
    listen 443 ssl;
    server_name chuanyi.example.com;

    # 前端静态产物
    root /opt/chuanyi/chuanyi-console/dist;
    try_files $uri $uri/ /index.html;

    # 后端 API 反代
    location /api/ {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
    }
    location /healthz { proxy_pass http://127.0.0.1:8000; }
    location /metrics { proxy_pass http://127.0.0.1:8000; }
}
```

然后只启用 `chuanyi-backend.service`，不用 frontend service。

**Docker compose 部署**：详见根目录的 `docker-compose.yaml` 和 `Dockerfile`。
