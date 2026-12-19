# YunStack 前端

基于 React、TypeScript 和 Vite 的课程学习助手界面。

## 本地运行

```bash
npm install
npm run dev
```

默认访问 `http://127.0.0.1:5173`。Vite 会将 `/api/*` 和 `/health` 代理到 `http://127.0.0.1:8000`，请先在项目根目录启动 FastAPI：

```bash
uvicorn app.main:app --reload
```

## 页面地址

- `/chat`：新对话。
- `/chat/{session_id}`：打开指定历史对话；刷新或复制该地址后仍会恢复该会话。
- `/practice`：课程练习。

页面导航会更新浏览器地址栏，浏览器前进/后退也会切换对应页面。

## Vercel 部署

将 Vercel 项目的 **Root Directory** 设置为 `frontend`。其中的 `vercel.json` 只把 `/chat`、`/chat/{session_id}` 和 `/practice` 这些前端页面路径回退到 `index.html`，不会改写 `/api/*` 请求。

注意：该回退只解决前端页面刷新/直达时的 404。生产环境仍需单独配置可访问的后端 API 地址；Vite 的本地代理只在开发时生效。

## 生产构建

```bash
npm run build
npm run preview
```

## 对话与练习

- 进入 `/chat` 开始新对话；进入 `/chat/{session_id}` 恢复指定对话。新对话仅重置前端状态，不删除历史数据。
- 聊天区域展示普通问答和练习入口；与会话题干、反馈准确匹配的历史消息会折叠为入口，不再追加整套题卡。
- 收到 SSE `metadata` 中的 `quiz` / `quizzes` 后进入课程练习。若事件未提供题目，流结束后通过会话接口核对是否确实新增题目；不根据用户输入的关键词或模型正文猜测出题。
- 练习页提供单题作答、题号导航、未答/错题筛选、独立白底 Markdown 讲评；已返回的作答与判分会恢复，接口未提供的标准答案不会补写。
- 同一会话内切换聊天/练习保留答题草稿；新对话和会话切换隔离旧请求。

## 验证

```bash
npm test
npm run build
# 先运行前端开发服务器，再执行浏览器回归（模拟 API，不访问真实模型或数据库）
npm exec --yes --package=playwright -- node tests/verify-practice-ui.mjs
```

浏览器脚本默认访问 `http://localhost:5173`，可通过 `UI_BASE_URL` 调整；默认使用 Windows 已安装的 Chrome。
截图输出到 `tests/artifacts/practice/`。
