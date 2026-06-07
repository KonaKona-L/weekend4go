# Weekend4Go

美团 AI Hackathon「本地探索：周末闲时活动规划」MVP。Demo 接受一句自然语言目标，生成下午 4-6 小时的吃喝玩方案，并在确认后模拟完成门票下单、餐厅订位或取号、配送和消息发送。

当前版本采用 `uni-app` 前端 + `FastAPI` 后端。核心 Agent 和 Mock API 保持独立，后续可以替换为真实美团/地图/订位数据源。

## 运行 CLI

```bash
python3 -m app.main
python3 -m app.main --message "今天下午4个人，2个男生2个女生，想轻松一点，有吃有玩，离家别太远。"
python3 -m app.main --execute
python3 -m app.main --json --execute
```

## 运行 FastAPI 后端

```bash
python3 -m pip install -r requirements.txt
python3 -m uvicorn app.server:app --reload --host 127.0.0.1 --port 8000
```

接口：

- `GET /health`
- `POST /api/plan`
- `POST /api/execute`

## 运行 uni-app 前端

```bash
cd frontend
npm install
npm run dev:h5
```

默认请求 `http://127.0.0.1:8000`。如需改后端地址，可设置 `VITE_API_BASE_URL`。

如果看到 `sh: uni: command not found`，通常是还没有在 `frontend` 目录执行 `npm install`，或安装失败导致 `node_modules/.bin/uni` 不存在。重新安装依赖后再执行 `npm run dev:h5`。

## 持久公网部署

推荐部署方式：后端部署到 Render 或 Railway，前端部署到 GitHub Pages。GitHub Pages 只能托管静态 H5，不能运行 FastAPI。

### 1. 部署后端

Render：

1. 把本项目推到 GitHub。
2. 打开 Render，选择 `New Web Service`。
3. 选择这个仓库。
4. Render 会读取 `render.yaml`。
5. 部署成功后，在服务页面复制公网地址，例如 `https://weekend4go-api.onrender.com`。
6. 访问 `https://你的后端域名/health`，看到 `{"status":"ok"}` 即可。

Railway：

1. 打开 Railway，选择 `Deploy from GitHub repo`。
2. 选择这个仓库。
3. Railway 会读取 `railway.json`。
4. 在服务的 Networking 里生成公网域名。
5. 访问 `https://你的后端域名/health` 验证。

### 2. 配置前端 API 地址

在 GitHub 仓库中进入：

`Settings -> Secrets and variables -> Actions -> New repository secret`

新增：

```text
Name: VITE_API_BASE_URL
Value: https://你的后端域名
```

不要带最后的 `/`。

### 3. 部署前端到 GitHub Pages

进入 GitHub 仓库：

1. `Settings -> Pages`
2. `Build and deployment -> Source` 选择 `GitHub Actions`
3. 推送到 `main` 分支，或手动运行 `Deploy Frontend to GitHub Pages`
4. 部署成功后访问：

```text
https://你的用户名.github.io/仓库名/
```

本项目已提供 `.github/workflows/deploy-pages.yml`。工作流会在 GitHub Actions 中执行：

```bash
cd frontend
npm ci
npm run build:h5
```

然后把 `frontend/dist/build/h5` 发布到 GitHub Pages。

## 测试

```bash
python3 -m unittest discover -s tests
```

## 当前实现

- `app/agent/graph.py`：图式 Agent 工作流，覆盖意图抽取、候选检索、路线估算、规划、校验和确认后执行。
- `app/tools/mock_meituan_api.py`：完整 Mock API，包含用户画像、POI/餐厅检索、空位检查、路线估算、预约、下单、取号、配送、消息发送。
- `app/data/*.json`：本地 POI、餐厅和用户 mock 数据。
- `app/main.py`：命令行 Demo。
- `app/server.py`：FastAPI 后端，提供规划和执行接口。
- `frontend/`：uni-app 前端，包含方案生成、确认执行、行程卡片、工具轨迹和执行结果。
- `docs/design.md`：两页内设计文档，覆盖 Planning 策略、工具调用链路、异常处理。
- `docs/meituan-local-activity-agent-plan.md`：更完整的方案与技术栈说明。

## 参考说明

用户提供的 `Diefeng-Hu/weekend-agent-demo` 是公开仓库。此前 GitHub 插件/API 路径失败，已通过页面访问和临时 clone 重新确认。参考分析见 `docs/reference-weekend-agent-demo.md`。本项目只借鉴产品和架构思路，不复制参考项目代码。
