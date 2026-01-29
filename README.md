# Sentiment Analysis（事件信号 / 舆情预测）

本项目包含 **FastAPI 后端** + **Vite 前端**，用于事件舆情分析与情绪预测。

---

## 项目结构

```text
.
├── main.py                 # FastAPI 入口（main:app）
├── requirements.txt        # Python 依赖
├── start.ps1               # Windows 本地开发启动脚本
├── start.sh                # Linux 服务器启动脚本
├── frontend/               # 前端（Vite）
│   ├── package.json
│   └── ...
└── README.md
```

---

## 运行环境要求

### 通用

- Git

### 后端

- Python 3.13.11
- Conda（推荐）或 venv

### 前端

- Node.js 18+
- npm

---

## 一、Windows 本地开发（开发模式）

> 适合功能开发与调试

### 1. 创建并激活 Conda 环境

```powershell
conda create -n Sentiment python=3.11
conda activate Sentiment
```

### 2. 安装后端依赖

```powershell
pip install -r requirements.txt
```

### 3. 安装前端依赖

```powershell
cd frontend
npm install
cd ..
```

### 4. 启动

```powershell
.\start.ps1
```

启动后：

- 前端：[http://localhost:5173](http://localhost:5173)
- 后端：[http://127.0.0.1:8000](http://127.0.0.1:8000)

---

## 二、Linux 服务器部署

### 1. 克隆代码

```bash
git clone <repo-url>
cd Sentiment
```

### 2. 创建并激活 Conda 环境

```bash
conda create -n Sentiment python=3.13
source ~/miniconda3/etc/profile.d/conda.sh
conda activate Sentiment
```

### 3. 安装后端依赖

```bash
pip install -r requirements.txt
```

### 4. 安装前端依赖

```bash
cd frontend
npm install
cd ..
```

### 5. 启动服务

```bash
chmod +x start.sh
./start.sh
```

启动后：

- 前端：http://<server-ip>:5173
- 后端：http://<server-ip>:8000

> 注意：服务器需放行对应端口（5173 / 8000）。

---

## 三、启动脚本说明

### Windows：`start.sh`

- 使用 Conda 激活环境
- 启动 FastAPI（`--reload`）
- 启动 Vite dev server
- 仅用于 **本地开发**

### Linux：`start.sh`

- 使用 bash + conda
- 后端监听 `0.0.0.0`
- 使用 `nohup` 后台运行
- 适合 **服务器运行**

---

## 五、后续优化方向（未实现）

- Docker / Docker Compose 部署
- systemd 服务守护
- 前端生产化部署（Nginx）
- 数据库从 SQLite 迁移到 PostgreSQL

---

## 维护说明

- 修改 Python 依赖后需更新 `requirements.txt`
- 修改启动方式需同步更新 `start.ps1 / start.sh`
- README 是部署的 **唯一可信入口**，请保持同步更新

---

## 连接服务器

- 服务器地址：10.253.50.112
- ssh admin@10.253.50.112
- Kingstar2022!
- curl -I https://api.deepseek.com
