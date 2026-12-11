export const meta = {
  name: 'ep24-production-audit',
  description: '并行盘点第24集脚本、提示词、资产、成片的产出与缺口，交叉核对后汇总',
  phases: [
    { title: '扫描', detail: '4 个读者并行盘点脚本/提示词/资产/成片' },
    { title: '核对', detail: '一致性与完整性双重检查' },
    { title: '汇总', detail: '生成制作状态报告' },
  ],
}

const ROOT = '/Users/liuzhigang/Desktop/短剧/短剧模板'

const SCAN_SCHEMA = {
  type: 'object',
  properties: {
    area: { type: 'string' },
    files: { type: 'array', items: { type: 'string' } },
    summary: { type: 'string' },
    gaps: { type: 'array', items: { type: 'string' } },
  },
  required: ['area', 'files', 'summary', 'gaps'],
}

const CRITIQUE_SCHEMA = {
  type: 'object',
  properties: {
    label: { type: 'string' },
    findings: { type: 'array', items: { type: 'string' } },
    severity: { type: 'string' },
  },
  required: ['label', 'findings'],
}

const AREAS = [
  {
    label: '剧情脚本',
    prompt: `只读盘点短剧第24集的「剧本与可拍剧情」区域，不要修改任何文件，不要读取 png/mp4 等二进制内容。
根目录：${ROOT}
1. 读取 ${ROOT}/第24集/可拍剧情/ 下全部 .md（目前只有 第26集_可拍剧情.md），以及 ${ROOT}/剧情知识.md。
2. 提取：本集共几场；每场的场号、地点、主要人物、一句话剧情；明确统计场号列表。
3. 特别核对：可拍剧情文件名写的是「第26集」，而目录是「第24集」——确认这是否是命名错位，并给出证据。
4. files 返回你实际读取或列出的文件路径；gaps 写你发现的缺失或矛盾（没有就空数组）。summary 用中文，包含场号清单与关键事实，不要臆测。`,
  },
  {
    label: '导演提示词',
    prompt: `只读盘点短剧第24集的「导演方案与 H3 提示词」区域，不要修改任何文件。
根目录：${ROOT}
1. 列出 ${ROOT}/第24集/h3_提示词/ 的全部文件名（约 58 个），按编号排序，找出编号序列中的缺号（如 01D 与 01D-1 的层级关系、01..N 的覆盖情况）。
2. 读取 ${ROOT}/第24集/docs/ 下的 H3导演思考.md、场01..场06 的「H3分组与接戏卡」、资产信息.md，概括：共几个场、多少分组、分组编号规则、每场覆盖到哪些编号段。
3. 抽查 3-5 个提示词文件，确认它们引用的参考帧/资产是否能对应上。
4. files 返回实际列出的路径（文件名太多可给目录+编号范围）；gaps 写缺号、未覆盖的场、引用对不上的问题。summary 用中文、给具体数字。`,
  },
  {
    label: '资产',
    prompt: `只读盘点短剧第24集的「资产」区域，不要修改任何文件，不要读取图片内容（可用 ls -la 看大小）。
根目录：${ROOT}
1. 统计 ${ROOT}/第24集/资产/ 下 人物、场景、道具 三个子目录各有多少文件，列出文件名。
2. 检查 ${ROOT}/第24集/资产说明/（当前为空）与 ${ROOT}/第24集/docs/资产信息.md 的内容，概括资产清单与状态表（如果有）。
3. 对照 ${ROOT}/第24集/docs/资产信息.md 或提示词里提到的资产名，检查资产目录里是否齐全；注意根目录 ${ROOT}/图片/ 里是否有可复用的素材。
4. files 返回路径；gaps 写缺失资产、空目录、说明与实物不一致等问题。summary 用中文、给具体数量。`,
  },
  {
    label: '成片与参考帧',
    prompt: `只读盘点短剧第24集的「成片与参考帧」区域，不要修改任何文件，不要打开视频或图片。
根目录：${ROOT}
1. 检查 ${ROOT}/第24集/视频/（当前为空）、${ROOT}/视频/、${ROOT}/第24集/参考帧/（约 69 个 png）、${ROOT}/第24集/图片/。
2. 参考帧按文件名归类：哪些分组有「剧情尾帧」、哪些有「全景尾帧」、是否有 v1/v2 多版本；统计覆盖的分组编号。
3. 根目录 ${ROOT}/视频/ 里的 mp4 是否属于第24集？按文件名判断并说明依据（可用 ls -la 看大小/时间）。
4. files 返回路径或目录+数量；gaps 写：本集成片是否为空、哪些分组缺尾帧、尾帧是否成对、版本混乱等。summary 用中文、给具体数字。`,
  },
]

phase('扫描')
log('4 个读者并行盘点脚本、提示词、资产、成片')
const scans = (await parallel(AREAS.map(a => () =>
  agent(a.prompt, { label: a.label, phase: '扫描', schema: SCAN_SCHEMA })
))).filter(Boolean)

const digest = scans.map(s =>
  `## ${s.area}\n文件：${s.files.join('、') || '（无）'}\n摘要：${s.summary}\n缺口：${s.gaps.join('；') || '无'}`
).join('\n\n')

phase('核对')
log('一致性核对 + 完整性批判')
const CHECKS = [
  {
    label: '一致性核对',
    prompt: `你是短剧制片的交叉核对员。基于下面 4 份扫描结果，并自行用 ls/Read 复核关键文件，检查跨区域一致性：
- 可拍剧情的场号（场01..场06）是否与 docs 接戏卡、h3_提示词的编号段一一对应；
- 每个提示词分组是否都有对应的参考帧/成片；
- 资产说明与实际资产目录是否一致；
- 可拍剧情文件名「第26集」与目录「第24集」的错位。
只报告有证据的问题，按严重度排序（阻断制作 / 影响接戏 / 仅命名）。findings 每条写清「证据 → 影响」。severity 用 高/中/低。

${digest}`,
  },
  {
    label: '完整性批判',
    prompt: `你是 completeness critic。基于下面 4 份扫描结果，回答：这次盘点漏了什么？
- 哪些区域/文件根本没被检查（例如音频、字幕、分镜表、根目录其他集）；
- 哪些结论只是推断、没有证据；
- 还缺哪种验证方式（如逐帧比对、编号脚本校验、资产引用扫描）。
findings 每条给出「缺什么 → 为什么重要 → 建议怎么补」。severity 用 高/中/低。

${digest}`,
  },
]
const critiques = (await parallel(CHECKS.map(c => () =>
  agent(c.prompt, { label: c.label, phase: '核对', schema: CRITIQUE_SCHEMA })
))).filter(Boolean)

phase('汇总')
log('汇总为制作状态报告')
const critiqueText = critiques.map(c => `### ${c.label}（${c.severity || '未分级'}）\n${c.findings.map(f => '- ' + f).join('\n')}`).join('\n\n')

const report = await agent(
  `你是这部短剧的制片统筹。把下面的扫描与核对结果汇总成一份中文 Markdown 报告，给制作负责人看。

要求：
1. 开头一句话结论：第24集当前处于什么阶段、最大的阻塞是什么。
2. 一张完成度表：环节（剧本/导演方案/H3提示词/资产/参考帧/成片）| 产出数量 | 状态（✅完成 / 🟡进行中 / 🔴缺失）| 主要风险。
3. 关键缺口：按严重度排序，每条带证据（文件名/数量），不要重复啰嗦。
4. 建议下一步：最多 5 条，按优先级，可执行。
5. 全文控制在 800 字以内；只写有证据的内容，推断要标注「推断」。

扫描结果：
${digest}

核对结果：
${critiqueText}`,
  { label: '汇总报告', phase: '汇总' }
)

return { agents: scans.length + critiques.length + 1, report }