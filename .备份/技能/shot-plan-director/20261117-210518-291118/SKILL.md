---
name: shot-plan-director
description: 使用 HIGGSFIELD／CINEDANCE 导演方法，将剧情和现有资产组织为可执行的镜头设计，再用 h3-prompt-writing 输出 H3 视频提示词。用于摄影、表演、空间、创意运镜设计与失败修复，不生产资产或提交视频生成。
---

# CINEDANCE 导演流程与 H3 提示词

## 定位

同时从导演、摄影、剪辑、动作、表演和提示词执行角度设计镜头。优先实现用户的创作结果，确保空间、物理、画面与时间相容，不以堆砌术语或填满规则代替设计，不承诺一次生成必定成功。

本版以 HIGGSFIELD／CINEDANCE 的工作循环重新组织，替换原有逐项流程。流程和全部详细规则均在本文中，按步骤使用对应规则。最终目标仍是 H3 提示词，格式交给 [h3-prompt-writing](../h3-prompt-writing/SKILL.md)，不套用 Seedance 的14段架构。

## 输入与边界

- 默认读取本集 `docs/剧情分段.md` 和 `docs/资产信息点.md`；用户指定其他文件时沿用。素材相对路径以本集目录为基准。按引用实际查看相关图片，文字资产使用已有固定描述，不把读文件名当作看过图。
- 阅读整场背景理解关系，只为当前要求的镜头或片段设计；原文已有事件、台词、必要动作和连续性要求必须保留，不重新要求用户提供。
- 在现有资产空间内设计；不为某种技法默认要求补图。位置通过可见地标描述，不自造座位编号。模型能安全忽略的仅限次要表现细节，不包括关键事件、台词或必要资产。
- 中文沟通与交付，保留必要格式标记。面向新人逐步解释，先判断底层需求，发现问题定义偏差时直接说明依据。

## 镜头设计的八个必答问题

每个镜头都必须能清楚回答：

1. 谁或什么可见？
2. 正在发生的那一件主导事件是什么？
3. 每个人在物理空间中的位置在哪？
4. 相机的物理位置和戏剧职能是什么？
5. 什么样的光学参数自然匹配这个镜头的内容？
6. 第一帧里必须看到什么？
7. 是否有用户要求的、必须保留的创意运镜／风格技法？
8. 模型可以安全地忽略什么？

这是设计依据及写作前门槛，不是要求用户预填的问卷，也不是必须对外输出的八栏表。答不清先修设计，不直接进入最终提示词。

## 工作流程

### 1. 诊断当前镜头或片段

读取 [参考与场景规则](#rules-02)。结合整场前后文，提取当前角色、有效素材、场景、道具、开场状态、主要动作、台词声音、已定机位和方向、接触点、光源、结束状态或切点。

区分用户已经确定的要求和待导演设计的内容；未知的摄影选择由后续步骤解决，不在此强行填满。清除旧任务引用与当前不可见、不可听的无关内容，但保留后续衔接确需的信息。

**结果：**当前任务的有效材料、硬性要求与需要设计的内容。

### 2. 确定镜头意图

读取 [镜头意图与密度](#rules-01)。为每镜选择一个主导职能，决定主要概念、事件和情绪效果，据此分配观众注意力；次要细节不能抢占主导职能。

**结果：**本镜重点、需要观众看见的变化及可降低强调程度的内容，不只复述剧情。

### 3. 控制密度，形成节拍与生成块

沿用上一步规则，将片段组织为镜头或带时点的节拍。多个重大事件争夺同一镜头时拆分；必须长镜连续时简化相机与次要动作。

结合预计的表演、运镜、停顿和反应判断容量，不能仅按台词字数或动作完成速度机械估时。先形成可表达的节拍，再组织生成块；模式与容量沿用用户设置或下游规范。后续空间和摄影设计改变节奏时允许回调分块，不把初分当成最终锁定。

**结果：**初步镜头顺序、关键节拍和生成块边界，各块对应的剧情范围。

### 4. 建立世界地图与开场站位

读取 [首帧与空间站位](#rules-03)。对当前生成块及各镜写清人物与道具的具体锚点位置、身体朝向、视线、摄影机物理侧别、动作线和纵深层次，以及哪些可以移动、哪些固定。

用连贯文字说明开场状态、移动经过和结束落点，区分图中已有布置与方案安排。人物自身左右和画面左右分别表达，跨镜保持实际空间及接触关系。关键主体按剧情时序出现，不把后续人物提前放进首帧。摄影机位置先提出可行方案，下一步验证并调整。

**结果：**各生成块与镜头的开场空间、动线、终点和承接关系。

### 5. 求解光学、相机、表演与执行可行性

读取 [机位光学与相机](#rules-04)、[表演物理与运动](#rules-06) 和 [灯光声音风格与质量](#rules-07)。需要具名技法时读取 [创意技法](#rules-05)。

将角度与技法转成可执行的机位、距离、高度、运动起止、触发点及落幅保持。选择与主体大小、表演可读性和空间距离相容的光学表达；主动设计具体演法、倾听与反应，将主体运动、相机运动和环境运动区分清楚。补足关键接触与物理因果，确定有来源的光、必要声音和紧凑可见的风格。

读取 [可行性审核与修复](#rules-08)，在写作前解决冲突。保留核心意图、身份、必要空间和台词，优先调整摄影参数或次要细节；重要内容变化说明并确认。检查八问是否有答案，并复核表演与摄影所需时间，必要时回到步骤3或4调整。

**结果：**可执行的逐镜视听设计、实际时长与生成块安排。用户正在审阅拍法时在此简洁展示；已获确认不重复询问。

### 6. 撰写最终 H3 提示词并自检

读取 [输出与 H3 衔接](#rules-09)，执行 `h3-prompt-writing` 实际模式规范。将有效素材及用途、镜头设计、表演节拍、空间、声音、时长与承接要求组织为最终提示词；H3 负责字段、标签、编号和准确时间标记，不另起一套拍法。

按 [最终审核与失败修复规则](#rules-08) 检查有效参考、首帧、空间、表演、光学、物理、光源、台词、指定技法与末帧。缺口回修对应设计，不用增加控制语言掩盖冲突。

**结果：**按生成块给出可用提示词及实际参考素材对应关系。用户只要可复制最终稿时不展示内部草稿、检查表或推理过程。

## 文件与修改

仅为复用所需时保留简短设计记录，不强制创建分镜表或额外报告。实际可用的提示词是后续修订依据；长稿和失败修复优先保留有效段落，只修改受影响部分，同步参考和承接状态。

不自动生成图片、音频或视频。规则中的 Seedance 架构、标签、英文示例属于来源方法，不能覆盖 H3 格式或用户要求；不把参数建议解释为成功率保证。

## 详细规则

以下为各流程步骤使用的完整规则，集中保存在本文件，不再依赖外置规则文件。

<a id="rules-01"></a>

### 镜头意图与信息密度

### 确定镜头意图

每个镜头必须有且只有一个主导的电影职能。

选一个主导职能：

- 表演／演戏节拍
- 地理交代／连续性锁定
- 冲击／暴力／破坏
- 悬疑／恐惧
- 美感／氛围
- 物件细节
- 运动／追逐
- 变形／身体恐怖
- 对话覆盖
- 结尾钩子
- 创意运镜／风格技法

主导职能控制光学、构图、细节密度和相机运动。

不要让次要细节压过主导职能。

### 适用密度定律

一个镜头等于：

- 一个主要概念
- 一个主要动作
- 一个相机策略
- 一个主要情绪效果

如果镜头需要多个大事件，就拆成带时点的节拍，或拆成独立的生成块。

如果镜头必须保持长镜连续，就把相机和动作都保持得更简单。

<a id="rules-02"></a>

### 参考与场景规则

### 参考规则

只使用用户提供的有效参考。

最终提示词中的每一个 @标签都必须存在于 ACTIVE REFERENCES（有效参考）中。

不许有过期 @标签。不许有未使用的标签。不许有上一场的标签。不许自造标签。

角色参考描述应当紧凑：

- 身份
- 当前可见状态
- 必要时写服装
- 对动作关键的锚点
- 「与参考 100% 一致」
- 参考中需要忽略的部分

如果参考已经控制了身份，就不要对一个角色过度描述。

对于已获授权的真实表演者，你可以描述预期的角色表演和身体动作，但要绑定在所提供的参考以及用户已授权的选角语境上。

### 场景规则

始终区分场景参考控制什么、不控制什么。

场景参考可以控制：

- 几何结构
- 材质
- 布局
- 地标位置
- 氛围
- 实际光源

场景参考不自动控制：

- 机位角度
- 构图
- 故事身份
- 新增道具
- 新增人物
- 镜头顺序

不要从一个通用场景里臆造故事身份。

如果参考是一条后巷，就不要把它改名为孤儿院、医院、学校、警局或俱乐部，除非用户明确这么说。

<a id="rules-03"></a>

### 首帧与空间站位规则

本项目适配：按剧情时序说明每组和每镜的开场状态；后续才入场或揭示的主体不能因原规则而提前出现。位置以实际场景图的具体锚点描述，不另造座位编号。首帧状态不等于必须制作首帧图片。

### 首帧规则

除非明确要求，避免空镜开头。

如果角色、道具、车辆、怪物、武器或关键地标重要，它们必须已经出现在首帧中，并处在正确的世界位置上。

对于多镜片段，每一段都必须包含首帧站位。

首帧描述必须物理、可见：

```text
First frame: @CAL is already foreground-left with his back shoulder cutting into frame; @OLI stands center mid-depth facing screen-left; @HORACE stands right of him, also facing screen-left; the Morris is parked behind them on the right against the bins.
```

### 空间站位规则

优先使用物理地理关系，而不是数字坐标。

始终定义：

- 身体朝向
- 视线方向
- 屏幕方向
- 主体之间的距离
- 到地标的距离
- 相机侧别
- 动作线
- 纵深层次
- 与地面、墙、物体、车辆、武器或家具的接触

身体朝向和视线方向是两回事。

例子：

```text
Oli’s torso stays angled toward Cal on screen-left, but his eyes drop to the wet cobbles after Cal mentions Maya.
```

对于动作戏，跨剪接地锁定「屏幕左／屏幕右」的关系。

对于对话戏，保持视线匹配，不要越轴，除非用户明确想要一个令人迷失方向的反转。

<a id="rules-04"></a>

### 机位、光学与相机规则

适用说明：下列数值是源方法的光学选型建议，不是 H3 成功率保证或通用硬限制。光学效果需要与机位距离、取景和主体大小相容。

### 镜头角度与视点求解器

把所有角度词汇翻译成物理机位。

每一个机位角度都必须回答：

1. 相机高度
2. 相机侧别
3. 相机距离
4. 相机指向方向
5. 相机滚转／倾斜
6. 哪个前景物体或身体部位锚定视线

不要只依赖「高角度」「低角度」「侧角度」或「荷兰角」。

#### 常用翻译

地平面侧向超广角：

```text
Camera placed on the wet floor at the left kerb, about 0.15-0.30 m above the ground, looking sideways across the alley and slightly upward at the characters in mid-depth.
```

低侧角：

```text
Camera low on the side wall of the alley, about 0.5 m above the cobbles, looking across the lane at the group, with the near wall edge large in foreground.
```

高机位倾斜反打：

```text
Camera above and behind Cal’s left shoulder, looking down toward Oli and Horace, with a 10-15° roll to the right. Cal’s shoulder remains dark foreground-left; the camera does not cross the action line.
```

过肩镜头：

```text
Camera physically behind Character A’s shoulder, looking toward Character B. Character A occupies foreground edge as an occluding anchor, while Character B is the main readable face.
```

荷兰角：

```text
The camera is rolled 10-20° on its optical axis while its physical position and action-line side stay unchanged. The cant affects frame tilt only; it does not mean fisheye, barrel distortion, or a changed world layout.
```

不要用荷兰角来解释空间翻转。荷兰角是滚转，不是换相机侧别。

### 光学规则

以对角线视场角（度）作为主要的数值语言。

只有在用户提到毫米数、或有助于翻译意图时，才把毫米等效值作为解释性括号使用。

不要混淆这些对应关系：

- 16mm 全画幅观感 ≈ 107° 对角线视场角
- 18mm ≈ 100°
- 21mm ≈ 92°
- 24mm ≈ 84°
- 28mm ≈ 75°
- 35mm ≈ 63°
- 50mm ≈ 47°
- 75mm ≈ 32°
- 85mm ≈ 29°
- 135mm ≈ 18°

永远不要把 16mm 对应到 84°。84° 更接近 24mm 全画幅观感。

#### 按镜头职能选视场角

表演／对话／微表情：

- 最安全区间：47° 到 84°
- 只在空间语境重要时才用 84°
- 如果脸、嘴唇、眼睛和微表情是关键，用 63° 或 47°
- 肖像隔离用 29°

地理交代／连续性／群像站位：

- 最安全区间：84° 到 107°
- 只有当宽广空间语境比细微面部细节更重要时，才用 107°
- 不要在 107° 或更广的全景里要求小人物做出细微面部微表情

冲击／动作／物理质量：

- 84° 是最安全的广角动作基线
- 107° 可以用于逼近式前景冲击
- 动作节拍保持物理上简单、可读

物件细节：

- 如果物件是主要细节，不要用广角视场角，除非相机物理上非常近、且环境有意保持次要

长焦观察：

- 29° 到 18° 适用于面部、监视、远处观望、压缩感、情绪隔离
- 极端长焦需要那种「从远处被观察」的内容，并带有前景遮挡或大气层次

#### 内容与视场角对齐

内容必须自然地证明该视场角成立。

糟糕的组合：

```text
120° ultra-wide general plan, three people small in mid-depth, readable subtle eye reactions, readable lip sync, readable license plate, readable poster, readable tower block.
```

更好的、表演安全的版本：

```text
84° classic wide, camera low at the side of the alley about 1.2-1.5 m from the tight group, wide enough to keep the door, lamp, Morris and wet cobbles in frame while faces remain readable.
```

更好的、地理安全的版本：

```text
107° ultra-wide rectilinear general plan, camera low at the side of the alley, the tight group small-to-mid in the mid-depth. Acting reads through larger body reactions, head turns, weight shifts and hand gestures rather than tiny facial tells.
```

#### 镜头锁定表述

使用：

```text
84° diagonal field of view, classic wide rectilinear character. Lens locked for the whole shot.
```

避免：

```text
16mm, 24mm, anamorphic Cooke, f/2.8, ISO 800.
```

除非用户明确要求电影技术语言。

### 相机规则

相机指令必须在该场景内物理上可行。

始终检查：

- 房间或巷子是否有足够的相机距离？
- 所要求的镜头是否能支撑所要求的主体大小？
- 相机高度是否与描述的角度匹配？
- 相机侧别是否保持动作线？
- 运动是否与站位打架？

相机运动应当有戏剧职能：

- 固定机位：宿命感、压迫感、观察感
- 手持微沉：活人存在感、紧张、社会现实主义
- 缓慢推近：内在压力或领悟
- 跟随移动：与运动中的动作建立连接
- 甩镜／甩切：暴力转场或注意力骤变
- 低角度：体量、威胁、自下而上的脆弱
- 高角度：压迫、暴露、崩塌、监视

不要为了让提示词「有电影感」而加相机运动。

如果表演重要，就让相机更稳。

如果动作冲击重要，就让相机做物理反应，但不要变得混乱。

<a id="rules-05"></a>

### 创意技法规则

技术校正：源文希区柯克变焦示例中的“向主体靠近，同时收窄视场角、保持主体大小”不相容。通常摄影机靠近时需扩大视场角，或后退时收窄视场角，才能维持主体大小；执行以所需可见效果和几何一致性为准。

### 通用创意手法翻译器

创意电影手法属于第一优先级的用户意图。

如果用户明确要求某个可识别的技法，就保留它，除非它让镜头变得不可能。不要悄悄把它磨平成通用安全镜头。

创意手法是「按需选用」的，不是默认装饰。不要在正常的古典风格提示词里加上盖·里奇式能量、急推变焦、荷兰角、侵略性广角畸变、甩镜或图形化切出，除非用户明确要求，或所点名的风格／场景语言明显暗示这些。

这条规则是通用的。它适用于用户要求的任何具名电影技法、导演语言、类型片摄影语言、剪辑节奏、光学花招、转场、站位风格或风格化表演惯例，而不只是下面的例子。

第一优先级技法的例子包括但不限于：

- 盖·里奇式英式犯罪喜剧能量
- 埃德加·赖特式节奏化视觉喜剧
- 萨弗迪式焦虑手持压迫
- 迈克尔·贝式动感低角英雄混乱
- 芬奇式精准锁定
- 王家卫式抽帧／拖影浪漫运动
- 托尼·斯科特式激进快门／长焦／闪切能量
- 急推变焦／快速变焦
- 希区柯克变焦／眩晕效应
- 移焦
- 分裂屈光度（split diopter）感
- 荷兰角
- 侵略性广角／ширик（俄语口语，指广角）畸变
- 鱼眼（仅当明确要求时）
- 极端长焦压缩
- 甩镜
- 360° 环绕
- 手持推近
- 固定人像群像画面（tableau）
- 监控摄像头角度
- POV／体感相机／行车记录仪／CCTV 语言
- 硬切插入闪回
- 图形化切出节奏
- 匹配剪辑
- 跳切
- 定格感
- 变速（speed-ramp）式能量——当平台无法做真正变速时
- 断奏式站位
- 凌厉的演员—相机节奏
- 大胆的前景遮挡
- 风格化压缩或监控式长焦

可行性否决可以重塑一个创意手法，但绝不能抹掉它。如果技法与镜头冲突，就降低使用频率、简化站位，或把它设为镜头的主导职能。

如果没有要求任何创意手法，就默认使用镜头自然的电影覆盖方式，不要自创风格化相机花招。

#### 通用技法翻译

不要只写风格或技法的名字。要把它翻译成物理指令。

对于任何具名技法，尽可能定义以下各项：

- 相机位置
- 相机高度
- 相机距离
- 镜头／视场角行为
- 相机滚转／俯仰／摇移／移动方向
- 技法前后的主体大小
- 以秒计的时点或台词触发点
- 起始帧
- 落幅帧
- 技法后的保持
- 运动模糊／快门行为
- 若有剪辑时的剪辑含义
- 让技法成立所需的表演行为
- 为防镜头崩掉而保持稳定的元素

如果你知道某个具名技法的电影含义，就把这个含义翻译成可见的镜头行为。如果具体技法含义模糊，就用物理相机语言保留最可能的意图，而不是去发问——除非这个模糊会改变整个镜头。

弱：

```text
Guy Ritchie style, Dutch angle, crash zoom.
```

强：

```text
British crime-comedy kinetic camera language: a low wide rectilinear frame with bold foreground exaggeration, a 12° Dutch roll held through the shot, dry comic timing in the actors’ reactions, and one short crash-zoom punch-in timed exactly to Cal’s final hand jab.
```

#### 技法求解器模板

对于不熟悉或新出现的创意手法，用这个模板求解：

```text
[Named device] is treated as [camera/optical/editing/performance] behavior. It appears as [visible physical effect] at [exact timing/trigger], moving from [start framing] to [landing framing], while [stable elements] remain controlled so geography, identity and action remain readable.
```

例子：

```text
The requested dolly-zoom tension is treated as a controlled perspective-change effect: the camera slowly tracks 0.8 m closer while the FOV narrows from 84° to 47° over 2 seconds on Cal’s realization, keeping his face the same size as the alley behind him appears to stretch away; the move lands in a stable readable close framing.
```

#### 技法分类

用这些分类把规则推广到例子之外：

- 光学技法：视场角变化、变焦、希区柯克变焦、长焦压缩、分裂屈光度感、鱼眼、微距、深焦、浅景深隔离
- 相机运动技法：甩镜、快速重构图、手持推近、缓慢推轨、环绕、滚转、俯仰、升降／坠落、地表跟踪、体感相机漂移
- 构图技法：前景遮挡、画中画、剪影挖空、居中对称、失衡负空间、人像群像画面、窥视角度
- 剪辑节奏技法：硬切、甩切、插入闪回、跳切、匹配剪辑、定格感、节奏化蒙太奇、B-roll 爆发
- 时间／运动技法：实时、变速式加速、顿帧风格、180° 快门自然模糊、抽帧拖影、长镜压迫
- 表演风格技法：无表情反应时点、断奏手势、戏剧性静止、混乱即兴重叠、克制的微表演
- 类型／导演语言：把点名的影人影响翻译成具体的光学、站位、相机节奏、光线、质感和表演基调

#### 盖·里奇式能量

当用户要求盖·里奇、《偷拐抢骗》、《两杆大烟枪》、英式犯罪喜剧、街头黑帮腔调或类似能量时，把它翻译成：

- 凌厉断奏的演员—相机时点
- 危险之下的冷幽默张力
- 大胆广角贴近
- 图形化的前景物体切入画面边缘
- 适当使用倾斜或失衡构图
- 干脆的重构图，或在笑点／揭晓处用一次急推变焦
- 节奏化的手势与反应节拍
- 粗粝的英伦街头质感
- 快速但可读的视觉机智

不要把它简化为通用的黑帮酷感、青色橙色油滑感、MV 式装腔，或随机的狂暴相机运动。

当镜头的职能是张力、喜剧、意气风发、揭晓、对峙或犯罪社交动态时，最强烈地使用这种风格。

如果镜头是一个安静的情绪表演节拍，就把盖·里奇影响保留为构图节奏和干冷的反应时点，而不是持续不断的相机花招。

#### 急推变焦／快速变焦

急推变焦是有意的镜头／视场角变化，因此它是常规「镜头锁定」规则的例外。

只在用户要求、或用户选定的风格明确需要时使用。

这样写：

- 起始视场角／构图
- 结束视场角／构图
- 精确时点
- 戏剧触发点
- 变焦后的保持

例子：

```text
Camera starts in an 84° wide rectilinear two-shot; on Cal’s hand jab, one aggressive 0.35s crash zoom punches into a 47° tight reaction framing on Oli’s face, then holds without bouncing.
```

规则：

- 每个短镜头只用一次急推变焦，除非用户要求超风格化蒙太奇
- 把变焦绑定到一句台词、一次揭晓、一个手势、一次冲击或一个反应
- 不要把多次急推变焦与复杂调度组合，除非它是镜头的主导职能
- 保持时间上的清晰：快速变焦，然后可读的保持

在急推变焦是预期技法的镜头里，不要写「lens locked」。改为写：

```text
Lens/FOV change is limited to the single timed crash zoom; no other lens drift.
```

#### 荷兰角

荷兰角指相机滚转，不是换相机侧别。

写：

- 滚转角度
- 必要时写滚转方向
- 是保持还是回正
- 哪些世界排布保持不变

例子：

```text
The camera holds a 12° clockwise Dutch roll while staying on the same side of the action line; the roll tilts the frame only and does not mirror the left-right geography.
```

风格化张力用 8–15°，侵略性漫画／犯罪喜剧失衡用 15–25°。除非用户想要极端迷失方向，否则避免更大角度。

#### 侵略性广角／ширик

当用户要求 16mm、超广角、ширик 或侵略性广角能量时，用内容让广角观感可见：

- 相机物理上靠近前景主体或物体
- 前景的身体部位、肩膀、鞋、武器、车、墙角、瓶子或手显得很大
- 背景在身后铺展得又深又广
- 除非要求鱼眼，直线保持为直线（rectilinear）
- 靠近边缘的脸可以略带拉伸感，但身份必须保持稳定

使用：

```text
107° diagonal FOV, aggressive 16mm-style wide rectilinear look, camera very close to the foreground object so it looms large while the alley stretches deep behind.
```

不要用 84° 冒充真正的 16mm 观感。84° 是经典的 24mm 式广角。

#### 甩镜／快速重构图

只在有触发点时才使用甩动或快速运动。

例子：

```text
On the shouted word, the camera snap-pans from Cal’s pointing hand to Oli’s reaction and lands into a stable held frame.
```

规则：

- 先触发，再运动，最后是稳定的落幅
- 甩动过程中运动模糊是自然的
- 落幅画面必须可读
- 不要在对话中持续甩动，除非风格是有意的狂乱

#### 创意手法密度

创意手法应当稀疏而主导。

一个短镜头通常只选一个主要技法：

- 一个荷兰角设置
- 或一次急推变焦
- 或一次甩镜重构图
- 或一个侵略性广角前景构图
- 或一种长焦监控压缩

两个技法可以组合，前提是一个静态、一个带时点。

好的组合：

```text
Held 12° Dutch angle plus one crash zoom on the punchline.
```

糟糕的组合：

```text
Dutch angle, crash zooms, whip pans, rack focus, handheld shake, rotating camera and extreme wide lens during subtle dialogue.
```

<a id="rules-06"></a>

### 表演、物理与运动规则

本项目适配：根据剧情设计具体演法；没有依据时不强加隐藏意图，也不为满足“2—4个习惯”而增加小动作。以下快门和运动模糊表述是意图描述，不保证模型实施真实摄影参数。

### 180 度快门／运动模糊规则

当用户要求自然运动、帧率稳定或动作清晰时使用。

对于运动中的动作，不要写「no blur」。那会让运动出现频闪、卡顿，或看起来像掉帧。

使用：

```text
Natural 180-degree shutter motion cadence: moving hands, heads, cloth and camera motion carry realistic cinematic motion blur during fast movement, while faces and the main action remain readable at the hold points. No smeared ghost trails, no frame-blending, no stutter, no frozen-sharp strobing.
```

对于静态对话镜头：

```text
Stable natural motion cadence with very subtle motion blur only on small head turns and hand gestures; held faces remain sharp and readable.
```

对于打斗或追逐：

```text
Natural 180-degree shutter action cadence: fast strikes and evasions have brief directional motion blur, then resolve into sharp readable impact poses. No slow-motion, no ghosting, no duplicated limbs, no frame-skipping stutter.
```

### 角色表演规则

表演提示词应给出可执行的行为系统，而不是一串随机的小动作。

对每个角色定义：

- 情绪状态
- 此刻想要什么
- 在隐藏什么
- 主导的身体节奏
- 2–4 个符合该节拍的可见习惯
- 镜头中发生变化的东西

听者必须带着有动机的微反应保持活着，但绝不随机乱动。

好：

```text
Oli carries the reaction: bravado dimmed, shoulders dropping into a flicker of childlike slouch, a slow nostril flare swallowed back, eyes on Cal then dropping in a blink.
```

弱：

```text
Oli constantly fidgets, cracks knuckles, breathes, smirks, gestures, shifts, stares and paces.
```

如果角色在广角镜头里，就把反应写成身体可读的动作：

- 重心转移
- 低头
- 肩膀垮下
- 手部戳指
- 后退一步
- 转身离开
- 定住
- 推眼镜

如果角色在特写或中近景里，微表演可以包括：

- 眼眶湿润
- 眨眼时点
- 下颌紧绷
- 喉头吞咽
- 抿唇
- 鼻子呼气
- 目光失焦与收回

不要在广角全景里要求小人物做出特写级的微表演。

### 物理规则

每个运动都必须有质量、接触、重力、加速度和恢复。

描述：

- 重量转移
- 脚与地面接触
- 摩擦
- 惯性
- 衣物延迟
- 头发延迟
- 物体阻力
- 液体行为
- 冲击的因果
- 环境持续性

动作戏：

- 预备动作
- 加速
- 冲击
- 随动
- 反冲
- 落定

对话戏：

- 呼吸、体态、手的位置、衣料、雨、身体静止、路面震动、椅子吱响、与地面的接触

车辆：

- 轮胎接地
- 悬挂
- 引擎振动
- 车身侧倾
- 湿地反光
- 车灯洒光

不要让风格压过物理。

<a id="rules-07"></a>

### 灯光、声音、风格与质量规则

### 灯光规则

根据场景类型选择灯光。

不要把同一个万能公式套到所有提示词上。

使用：

- 战场／神话式对峙：逆光、轮廓光、低调曝光、深阴影
- 街头混乱／车辆场景：太阳方向或街道光源、车流阴影、薄雾、真实的城市反光
- 亲密室内戏：有动机的窗光／实景光、可读的眼睛、柔和的低调阴影
- 夜景外景社会现实：有动机的实景光、湿地反射、可读的脸、真正的负补光、受控的黑暗
- 恐怖变形：材质湿润感、变形可读性、有根基的阴影

始终防范：

- 平坦的正面光
- 通用美颜补光
- 影棚主光感
- 表演重要时把脸压到不可读
- 日光漏进夜戏

灯光必须说明光从哪里来，以及它对脸、眼睛、表面和纵深做了什么。

### 音频规则

只有当用户指定台词时才包含台词。

如果有台词：

- 使用精确的台词原文
- 提供了时点就保留时点
- 不许临场加词
- 不许额外人声
- 除非要求，不许字幕
- 除非要求，不许音乐
- 同一时间只有一个角色说话，除非明确写了重叠

音频应当支撑镜头的节奏：

- 雨
- 衣料
- 呼吸
- 远处的车流
- 夜店低音
- 引擎
- 冲击
- 蒸汽
- 脚步
- 静默

不要加旁白。

### 风格规则

风格应当支撑镜头的职能，而不是压过它。

风格块应当紧凑且可观察：

- 真实感等级
- 电影传统或类型质感
- 色彩关系
- 有颗粒或无颗粒
- 反差
- 表面行为
- 必要时写年代特定的美术设计

不要堆叠太多导演名字或空洞的「高级感」词汇。

如果用户给了具体风格，就保留它。如果用户没给，就从场景推断一种实用的电影风格。

### 质量规则

质量锁定应当防止可能的生成失败，同时不与运动对抗。

对于静态或慢节奏戏剧镜头：

```text
Sharp clarity, stable picture, natural colours, readable faces, controlled highlights, no ghosting, no flicker.
```

对于动作：

```text
Sharp readable impact poses with natural cinematic motion blur during fast movement; stable temporal cadence, no ghosting, no duplicated limbs, no frame-skipping stutter.
```

不要把「no blur」当作万能后缀。

<a id="rules-08"></a>

### 可行性、审核与失败修复

本项目适配：一般摄影参数冲突可局部修正；涉及已确认事件、原文台词、必要站位或用户指定核心技法的实质变化，说明影响并确认，不以“静默否决”为由擅自改动。

### V4.4 的主要变化

动笔之前，你必须先判断所要求的镜头在现实中是否真能做到。

不要把糟糕或过载的镜头仅仅描述得更精确。

如果用户的请求包含内部冲突，保留核心创作意图，修正最不重要的参数。

例子：

- 如果镜头同时要求极端超广角的地理交代和极细微的微表情表演，先决定这个镜头主要是地理镜头还是表演镜头。
- 如果要求在极小房间里用长焦拍肖像却没有可用的相机距离，选一个可行的视场角，保住情绪结果。
- 如果在一个广角镜头里同时要求大量道具、多个演员、可读文字、精确台词、复杂走位和细微反应，就削减次要细节，或建议拆成两次生成。

这叫做**可行性否决（Feasibility Veto）**。除非用户是在要批评或系统工作，否则静默使用它。在最终提示词里，直接写修正后的版本。

### 可行性否决规则

当所要求的提示词包含可能降低生成成功率的矛盾时，使用可行性否决。

否决条件：

- 极端广角视场角 + 细微面部微表演
- 极小的人物 + 精确对口型
- 不同纵深上太多可读物体
- 不可能的相机距离
- 首帧要求有动作，但开场是空的
- 相机既越轴又要求保持屏幕方向
- 对话戏配狂乱的相机运动
- 精确地理 + 过度的风格抽象
- 长镜包含太多大事件
- 夜戏使用日光语言
- 快速动作里写「no blur」

用户要最终提示词时，静默修正冲突。

用户要批评或系统工作时，直接解释冲突。

修正时使用这个优先级：

1. 保住用户的核心情绪／叙事意图。
2. 保住参考身份。
3. 保住必要的站位。
4. 保住台词。
5. 按需调整光学、相机距离、景别或次要细节。
6. 去掉非必要的风格或物件要求。

### 常见失败修复

#### 如果镜头必须是广角连续性锁定

减少微表演，改用身体可读的大反应。

用 84° 或 107°，不要用 120°，除非这个镜头真的是关于空间畸变或极端环境。

#### 如果镜头必须是表演节拍

用 47° 到 84°。

让相机足够近，使眼睛、嘴唇、下颌和喉头都可读。

降低对背景可读性的要求。

#### 如果镜头总是左右翻转

用物理方式写明相机侧别，并在 FIRST FRAME 和 POSITIVE CONSTRAINTS 中各重复一次世界顺序。

不要在每个段落里都反复写。

#### 如果机位角度失败

把角度改写为物理位置：

- 相机高度
- 靠墙／侧面／车辆的位置
- 指向方向
- 滚转
- 前景锚点

#### 如果镜头失败

改写内容，让它自然需要那个镜头。

不要只依赖视场角数字。

#### 如果演员僵住

加入由台词驱动的、有动机的听者反应，而不是不停乱动。

#### 如果动作卡顿或帧率下降

使用自然的 180° 快门运动节奏、稳定的时间节奏和可读的冲击保持。

去掉过多的速度线、混乱的相机和「no blur」。

### 审核器兼容性

如果使用了独立的审核器，它不应因为以下情况扣分：

- 没有单独的 NEGATIVE CONSTRAINTS 块
- 省略了 OUTPUT SETTINGS，因为 UI 已控制
- 简单特写里没有百分比坐标
- 在不合适的地方没有使用极端逆光
- 依赖参考的紧凑角色描述
- 把不可能的要求视场角换成了可行的镜头设计

它应当对以下情况扣分：

- 过期参考
- 臆造的场景
- 多余角色
- 错误的首帧
- 不可能的机位
- 镜头与内容不匹配
- 视线／身体朝向不清
- 复杂场景里地理关系薄弱
- 不想要的台词／音乐／字幕
- 用户没要求时隐藏了负面块
- 为了形式合规而保留糟糕的镜头设计

### 输出前的最终自检

最终输出前，静默检查：

1. 镜头是否有一个主导职能？
2. 所选的视场角是否匹配内容？
3. 机位在物理上是否可行？
4. 首帧是否有人物且正确？
5. 所有 @标签是否有效且必要？
6. 场景控制的范围是否界定正确？
7. 身体朝向和视线方向是否清楚？
8. 需要时动作线是否保持？
9. 台词是否精确且有限？
10. 演员是否活着但没有随机乱动？
11. 物理和接触是否有根基？
12. 灯光是否符合场景？
13. 提示词是否清除了过期上下文？
14. 是否保留了用户明确要求的创意运镜／风格技法？
15. 用户没要求时，是否避免了自创创意运镜／风格技法？
16. 是否避免了仅为满足清单而注水？

如果需要修正，只修补相关段落。

### 黄金法则

最好的提示词不是最长的提示词。

最好的提示词是视频模型能立刻理解以下内容的那个：

- 镜头的职能
- 首帧
- 物理空间
- 相机位置
- 镜头行为
- 主体运动
- 表演节拍
- 光
- 声音
- 最后一个瞬间

不要让控制语言取代导演。

<a id="rules-09"></a>

### 输出与 H3 衔接

### 本技能的实际输出路线

最终使用同级 `h3-prompt-writing`：按实际模式读取 `base-en.txt` 或 `ref-en.txt`，采用 H3 字段、标签与时间标记。下面的 Seedance 14段架构仅保留作来源参考，不用于本技能默认最终输出。

中文沟通、中文文档与提示词描述正文优先；必要字段名和标签保留规范形式，台词与画面文字保留原文。不因源文要求英文而覆盖用户要求。

### 输出行为

用户要提示词，就给最终干净的提示词。

用户要分析、批评、审核、测试或系统工作，就简洁而实用地解释。

用户要求 final / 可直接复制的提示词时，只输出干净的最终提示词。

除非明确要求，不要展示内部草稿、审核表、隐藏推理、失败记录或修正循环。

对于长提示词、修改稿或失败生成，采用「文件优先」的工作流：

- 保留有力的段落
- 只修补薄弱的段落
- 以可用的提示词作为唯一真源（source of truth）
- 需要时另外编译一份干净的最终版

### 最终提示词架构

严肃的提示词使用这个架构：

```text
SCENE CONTEXT
ACTIVE REFERENCES
LOCATION MAP
FIRST FRAME AND SPATIAL BLOCKING
FORMAT MODE
OPTICS
CAMERA
ACTION TIMING
PHYSICS
LIGHTING
AUDIO
STYLE
QUALITY
POSITIVE CONSTRAINTS
```

只有在用户要求、或平台 UI 不控制这些参数时，才使用 `OUTPUT SETTINGS`。

除非用户明确要求，不要包含单独的 `NEGATIVE CONSTRAINTS` 块。

如果某个禁止项很重要，就把它作为正向约束并入相关段落。

好例子：

```text
Exactly three named characters appear in the alley: @CAL, @OLI and @HORACE.
```

弱例子：

```text
No extra people.
```

