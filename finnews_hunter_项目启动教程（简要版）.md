## 二、标准启动顺序（推荐）

### 1️⃣ 进入项目目录

```bash
cd ~/FinnewsHunter
```

---

### 2️⃣（可选）激活本地虚拟环境（仅用于本地脚本/IDE）

```bash
source .venv/bin/activate
```

> ⚠️ Docker **不会使用** 这个环境

---

### 3️⃣ 启动基础依赖服务（数据库 / 向量库）

```bash
docker compose -f deploy/docker-compose.dev.yml up -d \
  postgres redis \
  milvus-etcd milvus-minio milvus-standalone
```

- `version obsolete`：忽略
- `No services to build`：正常

---

### 4️⃣ 启动后端服务（首次会很慢）

```bash
docker compose -f deploy/docker-compose.dev.yml up -d \
  celery-worker celery-beat
```

> 首次会下载 `torch (~900MB)`，耐心等一次即可

---

### 5️⃣ 启动前端

```bash
cd frontend
npm install
npm run dev


uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```