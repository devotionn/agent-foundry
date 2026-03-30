# 部署指南 — Smart Doc Agent

## 快速开始（本地开发）

### 前置条件

- Python 3.11+
- Node.js 20+
- Docker + Docker Compose（可选，用于全栈本地运行）

### 方案 A：Docker Compose（推荐）

```bash
# 1. 克隆 / 进入工作区
cd workspaces/smart-doc-agent

# 2. 复制并填写环境变量
cp .env.example .env
# 编辑 .env：填写 DASHSCOPE_API_KEY

# 3. 启动所有服务
docker compose up --build

# 4. 打开浏览器
# 前端：http://localhost:3000
# API 文档：http://localhost:8000/docs
# 健康检查：http://localhost:8000/api/v1/health
```

### 方案 B：手动启动（无 Docker）

**后端**：

```bash
cd workspaces/smart-doc-agent/apps/api
pip install -r requirements.txt
cp ../../.env.example ../../.env  # 编辑 .env 文件
uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

**前端**：

```bash
cd workspaces/smart-doc-agent/apps/web
npm install
npm run dev
# 运行于 http://localhost:3000
```

---

## 环境变量

| 变量名                  | 是否必填 | 默认值                                              | 说明                                |
| ----------------------- | -------- | --------------------------------------------------- | ----------------------------------- |
| `DASHSCOPE_API_KEY`     | 是       | —                                                   | 阿里云 DashScope API Key            |
| `BASE_URL`              | 否       | `https://dashscope.aliyuncs.com/compatible-mode/v1` | LLM API 基础地址                    |
| `DEFAULT_MODEL`         | 否       | `qwen-plus`                                         | LLM 模型名称                        |
| `EMBEDDING_MODEL`       | 否       | `text-embedding-v1`                                 | 嵌入模型                            |
| `EMBEDDING_PROVIDER`    | 否       | `dashscope`                                         | `dashscope` 或 `local`（离线备用）  |
| `DATABASE_URL`          | 否       | `sqlite+aiosqlite:///./storage/app.db`              | SQLite 或 PostgreSQL URL            |
| `CHROMA_PERSIST_DIR`    | 否       | `./storage/indexes`                                 | ChromaDB 持久化目录                 |
| `UPLOAD_DIR`            | 否       | `./storage/uploads`                                 | 文件上传目录                        |
| `MAX_UPLOAD_SIZE_BYTES` | 否       | `10485760`（10 MB）                                 | 最大上传文件大小                    |
| `CORS_ORIGINS`          | 否       | `http://localhost:3000`                             | 逗号分隔的允许来源列表              |
| `LOG_LEVEL`             | 否       | `info`                                              | `debug`、`info`、`warning`、`error` |
| `LOG_FORMAT`            | 否       | `pretty`                                            | `pretty`（开发）或 `json`（生产）   |
| `RATE_LIMIT_UPLOAD`     | 否       | `10/minute`                                         | 上传速率限制                        |
| `RATE_LIMIT_CHAT`       | 否       | `30/minute`                                         | 对话速率限制                        |
| `SECRET_KEY`            | 否       | 自动生成                                            | HMAC 密钥（未来 JWT 支持）          |

---

## Docker Compose 服务

```yaml
services:
  api: FastAPI 后端，端口 :8000
  web: Next.js 前端，端口 :3000
```

存储目录挂载为 Docker 卷：

- `./storage/uploads` → API 容器
- `./storage/indexes` → API 容器

---

## 生产检查清单

对外暴露前，请确认：

- [ ] 将 `CORS_ORIGINS` 设为实际前端域名
- [ ] 将 SQLite 替换为 PostgreSQL：`DATABASE_URL=postgresql+asyncpg://user:pass@host/db`
- [ ] 将持久化 ChromaDB 替换为 pgvector（或将 ChromaDB 部署为独立服务）
- [ ] 通过 nginx/caddy 反向代理添加 HTTPS
- [ ] 将 `LOG_FORMAT` 设为 `json`，并将日志发送至日志服务
- [ ] 将 `SECRET_KEY` 设为随机 32 字节十六进制字符串
- [ ] 添加认证（JWT / API Key）
- [ ] 将进程内速率限制替换为 Redis 支持的 slowapi
- [ ] 在 docker-compose.yml 中设置资源限制
- [ ] 对 requirements.txt 运行 `pip audit`
- [ ] 使用 `docker scout` 或 `trivy` 扫描 Docker 镜像

---

## 禁用离线嵌入备用

默认情况下，若缺少 `DASHSCOPE_API_KEY`，系统会回退到 `LocalEmbeddings`（基于 Counter 的余弦相似度）。该方式在生产环境下有意识地保持较弱性能：

```bash
# 强制使用 dashscope，缺少 Key 时直接报错：
EMBEDDING_PROVIDER=dashscope
```

---

## 数据库迁移（SQLite → PostgreSQL）

```bash
# 安装异步 PostgreSQL 驱动
pip install asyncpg

# 更新 DATABASE_URL
DATABASE_URL=postgresql+asyncpg://user:pass@localhost:5432/smart_doc_agent

# 表结构由 SQLAlchemy 在启动时自动创建
# （生产环境中使用 Alembic 进行 Schema 迁移）
```

---

## 切换向量数据库（ChromaDB → pgvector）

向量数据库通过 `rag/vectorstore.py` 进行抽象。替换步骤：

1. 实现遵循同一接口的 `PgVectorStore`
2. 设置 `VECTOR_STORE_PROVIDER=pgvector` 和 `PG_CONNECTION_STRING=...`

接口契约：

```python
class VectorStore(Protocol):
    async def upsert(self, chunks: list[Chunk], embeddings: list[list[float]]) -> None: ...
    async def query(self, embedding: list[float], top_k: int, filter: dict) -> list[SearchResult]: ...
    async def delete_by_doc_id(self, doc_id: str) -> None: ...
```
