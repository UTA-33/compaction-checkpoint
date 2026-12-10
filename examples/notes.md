## 1. 当前目标
完成通用确定性检查点核心引擎（支持自定义研究主线），并验证在 Antigravity 与 DSH 两个平台上的复用效果。

## 2. 已确认进展
- 完成 `src/core/codec.js`、`renderer.js`、`archive.js` 零依赖抽离。
- 编写 `adapters/antigravity-skill/SKILL.md`。

## 3. 踩坑与否决
- 不要在配置写回时覆盖用户的 `libraryPath` 与 `notesPath`。

## 4. 下一步
1. 运行 `node examples/demo.mjs` 检查渲染输出格式。
2. 补齐 `codec.js` 与 `renderer.js` 的边界单元测试。
