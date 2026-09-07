# Spec: Tutorial Case Rebuild

## Objective

重构固定教程案件，让第一次游玩的玩家通过一个闭环理解暗线的核心调查方法：从数字记录中发现基础线索，比较来源与时间，在线索墙上进行联想，解锁高阶线索，再用完整证据链提交推理。教程不向玩家暴露红鲱鱼或答案字段。

## Scope

- 固定案件 `tutorial_001` 保持离线可玩，不依赖模型服务。
- 案件至少包含 3 条基础线索、2 条可解锁的联想链和可验证的时间线。
- 至少一个图片元数据与线索正文互相验证，兼容 Pexels/生图异步补图与本地占位图。
- 教程步骤覆盖取证、交叉验证、联想推理和提交结论。

## Commands

- Backend tests: `server/.venv/Scripts/python.exe -m pytest -q`
- Frontend lint: `client/npm.cmd run lint`
- Frontend build: `client/npm.cmd run build`

## Project Structure

- `server/data/cases/tutorial_001.json`: 离线教程案件事实源。
- `client/src/stores/tutorialStore.ts`: 教程步骤与触发条件。
- `client/src/pages/EvidenceWallPage.tsx`: 线索墙和联想操作。
- `server/src/routes/investigations.py`: 联想链 API。

## Testing Strategy

- 用案件校验器验证教程 JSON 的线索引用、联想链和图片元数据完整性。
- 保留现有后端测试，并增加教程数据契约测试，防止固定教程被改回无联想链或断链。
- 使用前端 lint/build 验证教程文案和数据类型变更。
- 通过本地 API 读取教程案，确认玩家响应可见线索、`deductions` 和图片描述均存在。

## Success Criteria

- 玩家首次进入教程时不会看到答案或“误导”提示。
- 玩家发现两条基础线索后，可以在线索墙通过“联想推理”解锁一条新的推理线索。
- 新线索自动进入发现列表并上墙，证据墙显示联想进度和解释。
- 教程引导玩家理解“单条线索不是结论，跨来源交叉验证才形成推理”。
- 教程案通过 `validate_case`，前后端验证命令全部通过。
