  # 无 AI 介入的静态恢复方案：追求最接近理论可读性

  ## Summary

  目标按两条线分开做恢复：

  - Electron/app.asar：追求接近 100% 的源码级恢复，可读性上限高。
  - Python/PyInstaller/PyArmor 服务层：在“仅静态、无 AI 介入”的约束下，不能承诺 100% 恢复；目标应改为“最大化恢复可执行逻辑与符号语义，尽可
能逼近人工可读
    源码”。

  已确认的样本结构：

  - 外层是 NSIS 安装包。
  - 前端主程序是 Electron 29.4.6，包含 resources/app.asar。
  - 服务层至少有 tk_proxy_server.exe 和 jike.exe，为 PyInstaller + CPython 3.9。
  - 服务层使用旧式 PyArmor pytransform/_pytransform.dll 路线，而不是 PyArmor 8+ 的 pyarmor_runtime_xxxxxx 路线。

  关键现实边界：

  - 在“仅静态”前提下，app.asar 可以做到非常接近原始源码。
  - PyArmor 保护过的 Python 模块无法保证 100% 恢复到作者原始源码；尤其无法静态恢复原始变量名、注释、格式、部分字符串构造方式，以及运行时解
密后的精确控制
    流形态。
  - C/C++ 原生组件如 _pytransform.dll、.pyd、WinDivert*.sys 不存在“源码级 100% 恢复”。

  ## Implementation Plan

  ### 1. Electron 前端恢复

  - 直接提取 resources/app.asar，保留完整目录树、文件时间戳和原始二进制资源。
  - 用 @electron/asar 提取 package.json、electron/*.js、dist/*、preload、ipcMain、更新逻辑和托盘逻辑。
  - 对 dist/assets/*.js 做非 AI 的源码还原：
    使用 source-map-explorer 或内嵌 sourcemap 检查；若无 map，则用 js-beautify/prettier/esbuild --format=iife/esm 做结构化格式化。
  - 恢复结果分三层保存：
    原始提取、格式化版、人工重命名版。
  - 对 Electron 部分建立模块图：
    main process、preload、renderer、service launcher、auto-update、IPC contract。
  - 交付标准：
    Electron 层应恢复成可直接阅读的 JS 项目结构，且主流程、IPC、窗口生命周期、服务拉起逻辑都能追踪。

  ### 2. PyInstaller 服务拆包

  - 对 tk_proxy_server.exe、jike.exe 分别做 CArchive 和 PYZ 全量提取。
  - 输出四类文件：
    裸 pyc/code object、PyArmor 保护模块、原生扩展 .pyd/.dll、运行时资源/证书/静态文件。
  - 固化版本事实：
    Python 版本、PyInstaller 代际、打包参数、入口脚本、依赖清单。
  - 对未被 PyArmor 包裹的模块，优先用 pycdc，uncompyle6 作为交叉验证，只接受“二者结果一致或人工校验通过”的反编译结果。
  - 对每个反编译成功模块保留：
    原始 pyc/raw marshal、反编译源码、人工修正版、函数清单、导入关系图。

  ### 3. PyArmor 静态恢复

  - 将模块分成三类：
    未保护模块、轻保护模块、核心 __pyarmor__/pytransform 模块。
  - 对旧式 pytransform 路线，优先走“静态剥壳”而不是直接逆 _pytransform.dll：
    先识别被保护模块的包装 stub，再抽取被加密的 code object、导入链、restrict mode 和 license 依赖点。
  - 使用专门针对旧版 PyArmor 的 unpack 路线，仅在离线静态条件下操作：
    PyArmor-Unpacker 作为主工具，失败后再进入手工分析。
  - 对失败模块，进入人工静态恢复：
    从包名、文件名、导入、字符串、常量表、异常文本、URL、API path、资源名恢复模块职责；
    建立“伪源码”而不是误报为“原始源码”。
  - 对 _pytransform.dll 的任务仅限于辅助静态理解：
    导出表、license 检查、hardware binding、restrict mode、advanced/super mode 能力边界。
  - 交付标准：
    形成“已恢复源码”“高可信伪源码”“仅行为摘要”三层成果，绝不把伪源码混充为原始源码。

  ### 4. 可读性最大化整理

  - 建立统一命名规范：
    保留原始模块路径，新增人工别名，不覆盖原始证据。
  - 对恢复出的 Python/JS 代码做纯人工可读化整理：
    格式化、拆长表达式、补函数签名、补最小注释、重建配置结构、重建调用链。
  - 维护一份 provenance 清单：
    每个文件标记来源为 原始 asar、反编译 pyc、PyArmor 静态恢复、人工重建。
  - 维护一份“不可恢复项”清单：
    原始变量名、注释、部分局部控制流、运行时解密字符串、原生扩展内部逻辑。

  ## Tooling

  优先工具链如下：

  - @electron/asar：提取 Electron 代码。
  - pyi-archive_viewer / pyinstxtractor-ng：拆 PyInstaller。
  - pycdc：Python 3.9 pyc/raw marshal 主反编译器。
  - uncompyle6：辅助比对，不作为主结果来源。
  - PyArmor-Unpacker：仅针对旧式 pytransform 路线尝试静态去保护。
  - Ghidra 或 IDA Free：仅分析 _pytransform.dll、.pyd、驱动和 native helper。
  - Diaphora/BinDiff 可选：若发现多个版本样本，用于比对 native runtime 差异。
  - Detect It Easy、PE-bear、objdump/pefile：辅助核验壳、导出表、资源结构。

  不建议作为主恢复链：

  - decompyle3，因为对 3.9 不合适。
  - PyArmor v8+ 专用 tooling，因为当前样本不是该架构。
  - 任何自动“美化即视为恢复成功”的流程。

  ## Test Plan

  - Electron 层：
    提取后的文件数、路径、入口文件、package.json、main/preload/renderer 三层必须完整。
  - PyInstaller 层：
    PKG、PYZ、入口脚本、依赖 pyd/dll、python39.dll 必须全部枚举。
  - Python 反编译层：
    每个模块标记“可运行源码 / 可读源码 / 伪源码 / 失败”。
  - PyArmor 层：
    对每个受保护模块明确是“成功静态还原”“仅恢复包装层”“仅恢复行为轮廓”。
  - 最终质量验收：
    关键业务链条至少能追踪到
    入口 -> 服务拉起 -> 代理/抓包 -> 平台 API/任务线程 -> 配置/存储
    且每条链路有对应的代码或高可信伪代码支撑。

  ## Assumptions

  - 按你的选择，本方案严格限定为“仅静态”，不使用运行时挂钩、内存转储、动态解密抓取。
  - “无 AI 介入”定义为：不用 LLM 自动补名、补注释、补伪源码；仅允许人工分析和传统逆向工具。
  - 100% 恢复 只对 Electron/app.asar 层接近成立；对 PyArmor 保护的 Python 和 native 组件不成立。
  - 若后续允许“隔离 Windows 动态运行”，则 Python 服务层的恢复上限会显著提高，方案应整体升级为“静态优先 + 动态补全”。