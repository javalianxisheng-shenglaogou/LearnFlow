# UI 全面修复实施计划

## 执行范围

依据 `docs/UI_DESIGN_GUIDELINES.md` 和 UI 审查报告，分批改善移动端可用性、页面信息层级、公共组件状态一致性和全局样式维护性。保留 Vue 3、TypeScript、Element Plus、Pinia、Vue Router 及现有 API 和业务流程，不修改后端接口、数据库结构、认证规则或业务数据定义。

当前 Git 仓库没有提交，已有文件均显示为未跟踪。本计划按现有文件增量修改，不运行清理或重置操作。

## 批次一：认证页面与应用外壳

涉及文件：

- `frontend/src/App.vue`
- `frontend/src/views/LoginView.vue`
- `frontend/src/views/RegisterView.vue`
- `frontend/src/views/OnboardingView.vue`
- `frontend/src/style.css`

工作项：

1. 修复 390px 下认证卡片及表单横向裁切，兼顾较宽的新手引导表单。
2. 检查 768px 和 1024px 下侧栏、顶栏、移动导航的交接断点。
3. 让九个移动导航入口保持可发现和易触达，避免新增导航状态导致路由与权限行为变化。
4. 保留认证表单验证、回车提交、错误反馈、登录重定向和引导流程。

验收：登录、注册和引导页在 390px 与 768px 无非预期横向溢出，主操作可见且可触达，桌面外壳路由状态正常。

## 批次二：基础样式一致性与重复规则

涉及文件：

- `frontend/src/style.css`

工作项：

1. 整理文件末尾重复的 M8 头像、隐私、会话追问与收藏规则，先核对选择器和媒体查询一致性再删除重复块。
2. 建立少量可复用的颜色和间距变量，保留现有主色语义和 Element Plus 状态色。
3. 收敛过度装饰的渐变、阴影和重复边框，只调整确认无信息/交互职责的装饰。
4. 检查焦点可见性、文字对比和触屏操作尺寸。

验收：所有页面仍使用既有状态配色和交互反馈，重复规则消失，构建通过，认证/外壳与一组核心页面截图回归。

## 批次三：首页与学习路径

涉及文件：

- `frontend/src/views/HomeView.vue`
- `frontend/src/views/PathView.vue`
- `frontend/src/style.css`

工作项：

1. 首页突出当前目标、当前任务和下一步操作，降低重复解释及统计区对主要任务的竞争。
2. 学习路径页优化生成入口、阶段进度、单元操作和版本历史的阅读顺序。
3. 保留现有数据、指标定义、状态判断、路由跳转及路径生成/管理行为。

验收：空数据、加载、错误、已生成路径和无目标状态均可辨识，桌面与手机布局完整。

## 批次四：资源、练习、错题和报告

涉及文件：

- `frontend/src/views/ResourcesView.vue`
- `frontend/src/components/ResourceCard.vue`
- `frontend/src/views/ExercisesView.vue`
- `frontend/src/components/ExerciseCard.vue`
- `frontend/src/views/WrongQuestionsView.vue`
- `frontend/src/views/ReportsView.vue`
- `frontend/src/components/ExportNoteButton.vue`
- `frontend/src/style.css`

工作项：

1. 整理资源页筛选、提示、推荐结果与收藏夹层级。
2. 统一练习设置、作答、结果和错题状态的主次关系。
3. 改善错题筛选、复习入口和空状态。
4. 调整报告列表与详情的窄屏阅读顺序，并保持学习笔记导出入口清晰。
5. 保留反馈、收藏、筛选、判题、复习、报告生成与导出行为。

验收：各类加载/空/错误/成功状态有清楚反馈，筛选和主要操作在 390px 与桌面端均可使用。

## 批次五：答疑、编程、档案和计时

涉及文件：

- `frontend/src/views/ChatView.vue`
- `frontend/src/views/CodingView.vue`
- `frontend/src/views/ProfileView.vue`
- `frontend/src/components/CodeEditor.vue`
- `frontend/src/components/MarkdownView.vue`
- `frontend/src/components/StudyTimerCard.vue`
- `frontend/src/style.css`

工作项：

1. 改善聊天主对话、会话管理、搜索和追问建议的触屏布局。
2. 梳理编程页题目、编辑、运行、判题、review、历史与对比的阅读路径。
3. 梳理档案页的个人信息、目标、账号安全和隐私高风险操作分区。
4. 明确计时器常用操作与手动补录的视觉权重。
5. 保留会话管理、Markdown/公式/代码复制、编辑器双向绑定、运行判题、提交对比、档案保存、改密、导出、注销和计时记录。

验收：键盘与触屏交互可达，弹窗适配窄屏，长内容、代码和表单不产生不可恢复的裁切。

## 每批执行与验证

每批开始前记录目标和文件范围。每批结束后运行 `npm run build`，按受影响功能做针对性操作检查，在 1440px、1280px、1024px、768px 和 390px 检查布局。后端回归只在发现 API/数据行为受影响时运行，不为纯视觉工作改动后端。

实施时用独立的本地后端进程、临时 SQLite 库和测试账户验证认证后的页面。截图、下载文件和验证脚本保存在系统临时目录。检查结束后通过注销接口清理测试账户。

发现会改变业务含义、API 约定、身份权限或核心操作路径的方案时，暂停该具体改动并在批次报告中列出影响。

## 记忆记录钩子

新增 `hooks/record_memory.py`，接收 JSON 输入中的批次标题和记录内容，在项目根目录上下文下将记录追加到 `docs/记忆.md`。每批完成后调用该脚本，记录涉及文件、修复点、验证结果和待办。脚本不得自动接收或记录密钥、密码、会话令牌或业务个人数据。

此脚本为项目内显式调用的完成记录钩子。当前没有可修改的项目钩子配置文件，不能假定外部编辑器会自动触发它。

## 实施与验收记录

| 批次 | 优先级 | 改动与效果 | 涉及的页面和组件 |
| --- | --- | --- | --- |
| 1 | P0、P1 | 认证表单适配窄屏，登录和注册统一走原生表单提交，引导校验显示在字段旁。960px 及以下通过导航抽屉访问九个入口。 | `App.vue`、`LoginView.vue`、`RegisterView.vue`、`OnboardingView.vue`、`style.css` |
| 2 | P1、P2 | 合并重复的 M8 样式。精简品牌、认证页和业务页头部的渐变及阴影，调整辅助文字颜色和焦点轮廓，为弹窗增加最大宽度。 | `style.css` |
| 3 | P1 | 首页将目标和今日任务移到统计之前，掌握度公式保留一处，学习建议使用中文难度。路径页加载失败时显示错误及重试操作。 | `HomeView.vue`、`PathView.vue`、`style.css` |
| 4 | P1、P2 | 资源页简化降级提示，移除无事件的 AI 讲解按钮。练习设置移到累计指标之前，错题空状态提供清除筛选，报告条目支持键盘选择和窄屏详情定位。修正笔记导出的新会话默认范围为 7 天。 | `ResourcesView.vue`、`ResourceCard.vue`、`ExercisesView.vue`、`WrongQuestionsView.vue`、`ReportsView.vue`、`ExportNoteButton.vue`、`style.css` |
| 5 | P0、P1、P2 | 窄屏答疑可展开会话列表，选择会话支持键盘操作。修复生成题目后编程编辑区在 390px 的溢出。编程自定义输入和计时补录收进可展开区域，档案页提供分区锚点和头像选中状态。 | `ChatView.vue`、`CodingView.vue`、`ProfileView.vue`、`StudyTimerCard.vue`、`style.css` |

### 验证结果

- `npm run build` 通过，其中包含 Vue TypeScript 类型检查。Vite 仍报告入口和编程页包体超过 500 kB。
- 使用 Chrome 浏览器检查全部 12 个页面存在对应的布局，并测量 1440、1280、1024、768、390px。最终 60 项路由宽度检查通过。另对已生成题目的练习页和编程页，在相同五档宽度完成 10 项测量。
- 实测 390px 登录表单完整显示。空表单能显示校验反馈；注册和三步引导、路径生成、资源收藏和编辑弹窗、出题作答、Monaco 运行和提交判题、移动端会话新建、发送、重命名、切换通过。
- 学习报告生成、列表与详情的焦点跳转、5 天范围的笔记生成与下载、学习时长补录、九入口抽屉及新建目标弹窗通过。补充验证登录表单回车提交、错题空状态下清除筛选及档案分区导航。临时测试账户注销返回 HTTP 200。
- 验证范围为 Chrome 的模拟视口及本地服务。Safari、真实手机、全部异常分支、生产 AI/搜索提供方与完整后端测试套件均待后续覆盖。

### 交互变更

960px 及以下，应用导航从页内入口切换为顶栏抽屉。答疑会话管理由对话区上方进入。计时补录与编程自定义输入需要先展开。认证、数据写入与导出沿用现有 API。
