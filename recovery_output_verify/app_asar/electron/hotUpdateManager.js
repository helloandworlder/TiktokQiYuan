/**
 * 热更新管理器
 * 负责检测、下载、应用热更新
 */

const { app, ipcMain } = require('electron')
const axios = require('axios')
const fs = require('fs')
const originalFs = require('original-fs') // 未经 asar 补丁的原始 fs 模块
const path = require('path')
const crypto = require('crypto')
const log = require('electron-log/main')

class HotUpdateManager {
  constructor(mainWindow) {
    this.mainWindow = mainWindow

    // 热更新 URL - 从 package.json 读取
    let updateUrl = '' // 默认正式环境
    try {
      // 使用 require 读取 package.json（会自动处理 asar 路径）
      const packageJson = require(path.join(app.getAppPath(), 'package.json'))
      if (packageJson.hotUpdate && packageJson.hotUpdate.url) {
        updateUrl = packageJson.hotUpdate.url
        log.info('从 package.json 读取热更新 URL:', updateUrl)
      }
    } catch (error) {
      log.warn('读取 package.json 失败，使用默认 URL:', error.message)
    }

    // 环境变量优先级最高
    this.updateUrl = process.env.HOT_UPDATE_URL || updateUrl
    this.currentVersion = app.getVersion()
    this.tempDir = path.join(app.getPath('temp'), 'jike-updates')
    this.isUpdating = false

    log.info(`热更新配置: URL=${this.updateUrl}, 版本=${this.currentVersion}`)
    this.init()
  }

  init() {
    // 创建临时目录
    if (!fs.existsSync(this.tempDir)) {
      fs.mkdirSync(this.tempDir, { recursive: true })
    }

    // 注册 IPC 事件
    ipcMain.handle('hot-update:check', () => this.checkForUpdates())
    ipcMain.handle('hot-update:download', () => this.downloadUpdates())
    ipcMain.handle('hot-update:apply', () => this.applyUpdates())
    ipcMain.handle('app:get-version', () => app.getVersion())  // 获取应用版本号

    // 监听重启应用事件
    ipcMain.on('app-restart', () => {
      log.info('收到重启应用请求')
      this.restartApp()
    })

    log.info('热更新管理器已初始化')
  }

  /**
   * 检查更新
   */
  async checkForUpdates() {
    try {
      log.info('检查更新...')
      this.sendProgress('checking', '正在检查更新...')

      // 1. 获取服务器清单
      const manifestUrl = `${this.updateUrl}update-manifest.json?t=${Date.now()}`
      const response = await axios.get(manifestUrl)
      const serverManifest = response.data

      log.info('服务器版本:', serverManifest.version)
      log.info('当前版本:', this.currentVersion)

      // 2. 比对版本
      if (this.compareVersion(serverManifest.version, this.currentVersion) <= 0) {
        log.info('已是最新版本')
        return {
          hasUpdate: false,
          message: '已是最新版本'
        }
      }

      // 3. 计算需要更新的内容
      const updateInfo = await this.calculateUpdates(serverManifest)

      log.info('发现更新:', updateInfo)

      this.sendProgress('update-available', '发现新版本', {
        version: serverManifest.version,
        updateInfo,
        changelog: serverManifest.changelog || null
      })

      return {
        hasUpdate: true,
        version: serverManifest.version,
        updateInfo,
        manifest: serverManifest
      }
    } catch (error) {
      log.error('检查更新失败:', error)
      log.error('错误堆栈:', error.stack)
      this.sendProgress('error', `检查更新失败: ${error.message}`)
      throw error
    }
  }

  /**
   * 计算需要更新的内容（简化版：仅 asar + service 两级更新）
   */
  async calculateUpdates(serverManifest) {
    const updates = {
      electron: { needUpdate: false, size: 0 },
      service: { needUpdate: false, files: [], totalSize: 0, version: serverManifest.components.service.version }
    }

    // 1. 检查 app.asar 更新
    // 由于 Vite 每次打包文件名都会变化(带 hash)，前端文件级更新意义不大
    // 因此统一采用 asar 整体更新
    const asarInfo = serverManifest.components.electron.file
    const localAsarPath = path.join(process.resourcesPath, 'app.asar')

    log.info(`检查本地 asar 路径: ${localAsarPath}`)
    log.info(`process.resourcesPath: ${process.resourcesPath}`)

    try {
      if (fs.existsSync(localAsarPath)) {
        log.info('app.asar 文件存在，计算 hash...')
        const localAsarHash = await this.getFileHash(localAsarPath)
        log.info(`本地 hash: ${localAsarHash}, 服务器 hash: ${asarInfo.hash}`)
        if (localAsarHash !== asarInfo.hash) {
          log.info('app.asar hash 不匹配，需要更新')
          updates.electron.needUpdate = true
          updates.electron.size = asarInfo.size
          updates.electron.hash = asarInfo.hash
          updates.electron.url = asarInfo.url
        }
      } else {
        log.warn('app.asar 不存在，需要完整更新')
        updates.electron.needUpdate = true
        updates.electron.size = asarInfo.size
        updates.electron.hash = asarInfo.hash
        updates.electron.url = asarInfo.url
      }
    } catch (error) {
      log.error('检查 app.asar 时出错:', error)
      throw new Error(`检查 app.asar 失败: ${error.message}`)
    }

    // 2. 检查服务文件更新 (jike.exe, xray.exe)
    const serviceFiles = serverManifest.components.service.files
    const serviceDir = this.getServicePath()

    log.info(`检查服务文件目录: ${serviceDir}`)

    try {
      for (const [fileName, fileInfo] of Object.entries(serviceFiles)) {
        const localFile = path.join(serviceDir, fileName)
        log.info(`检查服务文件: ${localFile}`)

        // 文件不存在或哈希不匹配
        if (!fs.existsSync(localFile)) {
          log.info(`${fileName} 不存在，需要下载`)
          updates.service.files.push({
            name: fileName,
            size: fileInfo.size,
            hash: fileInfo.hash,
            url: fileInfo.url
          })
          updates.service.totalSize += fileInfo.size
        } else {
          const localHash = await this.getFileHash(localFile)
          if (localHash !== fileInfo.hash) {
            log.info(`${fileName} hash 不匹配，需要更新`)
            updates.service.files.push({
              name: fileName,
              size: fileInfo.size,
              hash: fileInfo.hash,
              url: fileInfo.url
            })
            updates.service.totalSize += fileInfo.size
          }
        }
      }
    } catch (error) {
      log.error('检查服务文件时出错:', error)
      throw new Error(`检查服务文件失败: ${error.message}`)
    }

    updates.service.needUpdate = updates.service.files.length > 0

    return updates
  }

  /**
   * 下载更新
   */
  async downloadUpdates() {
    if (this.isUpdating) {
      return { success: false, message: '正在更新中...' }
    }

    this.isUpdating = true

    try {
      // 重新检查更新,获取最新清单
      const checkResult = await this.checkForUpdates()
      if (!checkResult.hasUpdate) {
        this.isUpdating = false
        return { success: false, message: '已是最新版本' }
      }

      const { updateInfo, manifest } = checkResult

      // 下载 app.asar (前端 + 主进程)
      if (updateInfo.electron.needUpdate) {
        await this.downloadAsar(updateInfo.electron)
      }

      // 下载服务文件
      if (updateInfo.service.needUpdate) {
        await this.downloadServiceFiles(updateInfo.service.files)
      }

      log.info('所有文件下载完成')
      this.sendProgress('download-complete', '下载完成')

      return { success: true, message: '下载完成', updateInfo }
    } catch (error) {
      log.error('下载失败:', error)
      this.sendProgress('error', '下载失败: ' + error.message)
      this.isUpdating = false
      throw error
    }
  }

  /**
   * 下载前端文件 (已弃用 - 由于 Vite 文件名每次都变，改为 asar 整体更新)
   */
  // async downloadFrontendFiles(files) {
  //   log.info(`下载 ${files.length} 个前端文件...`)
  //   this.sendProgress('downloading', `正在下载前端文件 (0/${files.length})`)
  //
  //   for (let i = 0; i < files.length; i++) {
  //     const file = files[i]
  //     const savePath = path.join(this.tempDir, 'frontend', file.path)
  //
  //     // 创建目录
  //     fs.mkdirSync(path.dirname(savePath), { recursive: true })
  //
  //     // 下载文件
  //     const response = await axios.get(file.url, { responseType: 'arraybuffer' })
  //     fs.writeFileSync(savePath, response.data)
  //
  //     // 验证哈希
  //     const downloadedHash = this.getFileHash(savePath)
  //     if (downloadedHash !== file.hash) {
  //       throw new Error(`文件 ${file.path} 哈希验证失败`)
  //     }
  //
  //     this.sendProgress('downloading', `正在下载前端文件 (${i + 1}/${files.length})`)
  //     log.info(`✓ ${file.path}`)
  //   }
  //
  //   log.info('前端文件下载完成')
  // }

  /**
   * 下载 app.asar
   */
  async downloadAsar(asarInfo) {
    log.info('下载 app.asar...')
    log.info(`URL: ${asarInfo.url}`)
    log.info(`预期大小: ${(asarInfo.size / 1024 / 1024).toFixed(2)}MB`)
    log.info(`预期 hash: ${asarInfo.hash}`)

    this.sendProgress('downloading', '正在下载主程序...')

    const savePath = path.join(this.tempDir, 'app.asar')
    log.info(`保存路径: ${savePath}`)

    // 确保临时目录存在
    if (!fs.existsSync(this.tempDir)) {
      fs.mkdirSync(this.tempDir, { recursive: true })
      log.info('创建临时目录')
    }

    const response = await axios.get(asarInfo.url, {
      responseType: 'arraybuffer',
      onDownloadProgress: progressEvent => {
        const percent = Math.round((progressEvent.loaded * 100) / progressEvent.total)
        this.sendProgress('downloading', `正在下载主程序 (${percent}%)`)
      }
    })

    log.info(`下载完成，实际大小: ${(response.data.length / 1024 / 1024).toFixed(2)}MB`)

    // 使用 original-fs 写入 asar 文件（避免 Electron 的 asar 拦截）
    try {
      originalFs.writeFileSync(savePath, Buffer.from(response.data))
      log.info('文件写入成功')
    } catch (writeError) {
      log.error('写入文件失败:', writeError)
      throw new Error(`写入 app.asar 失败: ${writeError.message}`)
    }

    // 验证文件是否存在
    if (!originalFs.existsSync(savePath)) {
      throw new Error('app.asar 写入后文件不存在')
    }

    const actualSize = originalFs.statSync(savePath).size
    log.info(`写入后文件大小: ${(actualSize / 1024 / 1024).toFixed(2)}MB`)

    // 验证大小
    if (actualSize !== asarInfo.size) {
      log.error(`文件大小不匹配! 预期: ${asarInfo.size}, 实际: ${actualSize}`)
      throw new Error(`app.asar 大小验证失败 (预期 ${asarInfo.size} 字节, 实际 ${actualSize} 字节)`)
    }

    // 验证哈希
    log.info('开始计算文件 hash...')
    const downloadedHash = await this.getFileHash(savePath)
    log.info(`下载文件 hash: ${downloadedHash}`)

    if (downloadedHash !== asarInfo.hash) {
      log.error('Hash 不匹配!')
      throw new Error('app.asar 哈希验证失败')
    }

    log.info('✅ app.asar 下载并验证完成')
  }

  /**
   * 下载服务文件
   */
  async downloadServiceFiles(files) {
    log.info(`下载 ${files.length} 个服务文件...`)
    this.sendProgress('downloading', `正在下载服务文件 (0/${files.length})`)

    for (let i = 0; i < files.length; i++) {
      const file = files[i]
      const savePath = path.join(this.tempDir, 'service', file.name)

      // 创建目录
      fs.mkdirSync(path.dirname(savePath), { recursive: true })

      // 下载文件
      log.info(`下载 ${file.name}...`)
      const response = await axios.get(file.url, {
        responseType: 'arraybuffer',
        onDownloadProgress: progressEvent => {
          const percent = Math.round((progressEvent.loaded * 100) / progressEvent.total)
          this.sendProgress('downloading', `正在下载服务 (${percent}%)`)
        }
      })

      fs.writeFileSync(savePath, response.data)

      // 验证哈希
      const downloadedHash = await this.getFileHash(savePath)
      if (downloadedHash !== file.hash) {
        throw new Error(`文件 ${file.name} 哈希验证失败`)
      }

      this.sendProgress('downloading', `正在下载服务文件 (${i + 1}/${files.length})`)
      log.info(`✓ ${file.name}`)
    }

    log.info('服务文件下载完成')
  }

  /**
   * 应用更新（简化版：仅 asar + service 两级更新）
   */
  async applyUpdates() {
    try {
      log.info('应用更新...')
      this.sendProgress('applying', '正在应用更新...')

      let applied = false

      // 1. 应用服务文件更新 (需要先停止进程)
      const servicePath = path.join(this.tempDir, 'service')
      if (fs.existsSync(servicePath)) {
        await this.applyServiceUpdate(servicePath)
        applied = true
      }

      // 2. 应用 asar 更新 (包含前端 + 主进程)
      const newAsarPath = path.join(this.tempDir, 'app.asar')
      if (fs.existsSync(newAsarPath)) {
        await this.applyAsarUpdate(newAsarPath)
        applied = true
      }

      if (!applied) {
        throw new Error('没有可应用的更新')
      }

      // 4. 清理临时文件
      this.cleanupTemp()

      log.info('更新应用完成')
      this.sendProgress('complete', '更新完成,请重启应用')
      this.isUpdating = false

      return { success: true, message: '更新完成,请重启应用' }
    } catch (error) {
      log.error('应用更新失败:', error)
      this.sendProgress('error', '应用更新失败: ' + error.message)
      this.isUpdating = false
      throw error
    }
  }

  /**
   * 应用服务文件更新
   */
  async applyServiceUpdate(sourcePath) {
    log.info('应用服务文件更新...')

    const targetPath = this.getServicePath()
    const { exec } = require('child_process')

    // 获取需要更新的文件列表
    const files = fs.readdirSync(sourcePath)

    for (const fileName of files) {
      const sourcePath = path.join(this.tempDir, 'service', fileName)
      const targetPath = path.join(this.getServicePath(), fileName)
      const backupPath = path.join(this.getServicePath(), `${fileName}.backup`)

      // 如果是 jike.exe,需要先停止进程
      if (fileName === 'jike.exe') {
        log.info('停止 jike.exe 进程...')
        await this.stopServiceProcess()
        await this.sleep(1000) // 等待进程完全停止
      }

      // 备份当前版本
      if (fs.existsSync(targetPath)) {
        try {
          fs.copyFileSync(targetPath, backupPath)
          log.info(`✓ 备份 ${fileName}`)
        } catch (err) {
          log.warn(`备份 ${fileName} 失败:`, err)
        }
      }

      // 尝试替换文件,最多重试 3 次
      let replaced = false
      for (let i = 0; i < 3; i++) {
        try {
          fs.copyFileSync(sourcePath, targetPath)
          log.info(`✓ 更新 ${fileName}`)
          replaced = true
          break
        } catch (err) {
          log.warn(`替换 ${fileName} 失败 (尝试 ${i + 1}/3):`, err)
          await this.sleep(500)
        }
      }

      if (!replaced) {
        // 恢复备份
        if (fs.existsSync(backupPath)) {
          fs.copyFileSync(backupPath, targetPath)
        }
        throw new Error(`无法替换 ${fileName},可能文件被占用`)
      }
    }

    log.info('服务文件更新完成')
  }

  /**
   * 应用前端文件更新 (已弃用 - 由于 Vite 文件名每次都变，改为 asar 整体更新)
   */
  // async applyFrontendUpdate(sourcePath) {
  //   log.info('应用前端文件更新...')
  //
  //   const targetPath = this.getDistPath()
  //
  //   // 递归复制文件
  //   this.copyRecursive(sourcePath, targetPath)
  //
  //   log.info('前端文件更新完成')
  // }

  /**
   * 应用 asar 更新
   */
  async applyAsarUpdate(newAsarPath) {
    log.info('应用 app.asar 更新...')
    log.info(`源文件: ${newAsarPath}`)

    const targetAsarPath = path.join(process.resourcesPath, 'app.asar')
    const backupPath = path.join(process.resourcesPath, 'app.asar.backup')

    log.info(`目标文件: ${targetAsarPath}`)
    log.info(`备份路径: ${backupPath}`)

    // 验证源文件存在
    if (!originalFs.existsSync(newAsarPath)) {
      throw new Error(`源 asar 文件不存在: ${newAsarPath}`)
    }

    const newAsarSize = originalFs.statSync(newAsarPath).size
    log.info(`新 asar 文件大小: ${(newAsarSize / 1024 / 1024).toFixed(2)}MB`)

    // 备份当前版本（使用 original-fs）
    if (originalFs.existsSync(targetAsarPath)) {
      try {
        originalFs.copyFileSync(targetAsarPath, backupPath)
        log.info('✓ 已备份当前版本')
      } catch (backupError) {
        log.error('备份失败:', backupError)
        throw new Error(`备份 app.asar 失败: ${backupError.message}`)
      }
    }

    // 替换新版本（使用 original-fs）
    try {
      originalFs.copyFileSync(newAsarPath, targetAsarPath)
      log.info('✓ 已替换新版本')
    } catch (copyError) {
      log.error('替换失败:', copyError)
      // 尝试恢复备份
      if (originalFs.existsSync(backupPath)) {
        try {
          originalFs.copyFileSync(backupPath, targetAsarPath)
          log.info('已恢复备份')
        } catch (restoreError) {
          log.error('恢复备份失败:', restoreError)
        }
      }
      throw new Error(`替换 app.asar 失败: ${copyError.message}`)
    }

    // 验证替换后的文件
    if (!originalFs.existsSync(targetAsarPath)) {
      throw new Error('替换后目标文件不存在')
    }

    const targetSize = originalFs.statSync(targetAsarPath).size
    log.info(`替换后文件大小: ${(targetSize / 1024 / 1024).toFixed(2)}MB`)

    if (targetSize !== newAsarSize) {
      throw new Error(`替换后文件大小不匹配 (预期 ${newAsarSize}, 实际 ${targetSize})`)
    }

    log.info('✅ app.asar 更新完成')
  }

  /**
   * 获取 dist 目录路径
   */
  getDistPath() {
    if (app.isPackaged) {
      // 生产环境: 从 asar 中解压到临时目录
      // 或者直接修改 asar 里的文件(更复杂)
      // 这里简化处理,假设 dist 在 app.asar 外
      return path.join(process.resourcesPath, 'dist')
    } else {
      // 开发环境
      return path.join(__dirname, '../dist')
    }
  }

  /**
   * 获取 service 目录路径
   */
  getServicePath() {
    if (app.isPackaged) {
      // 生产环境: service 目录在应用根目录下
      return path.join(process.resourcesPath, '../service')
    } else {
      // 开发环境
      return path.join(__dirname, '../app')
    }
  }

  /**
   * 停止服务进程
   */
  async stopServiceProcess() {
    const { exec } = require('child_process')

    return new Promise((resolve, reject) => {
      try {
        if (process.platform === 'darwin') {
          exec('pkill -9 jike', (error, stdout, stderr) => {
            // 忽略错误(进程可能不存在)
            log.info('已发送停止 jike 进程信号 (macOS)')
            resolve()
          })
        } else {
          exec('taskkill /im jike.exe /f', (error, stdout, stderr) => {
            // 忽略错误(进程可能不存在)
            log.info('已发送停止 jike.exe 进程信号 (Windows)')
            resolve()
          })
        }
      } catch (error) {
        log.warn('停止服务进程出错:', error)
        resolve() // 继续执行,不抛出错误
      }
    })
  }

  /**
   * 延迟函数
   */
  sleep(ms) {
    return new Promise(resolve => setTimeout(resolve, ms))
  }

  /**
   * 计算文件哈希
   * 使用流式读取，避免大文件内存占用
   */
  getFileHash(filePath) {
    // 对于 asar 文件，必须使用 original-fs，否则会被 Electron 重定向
    const fileSystem = filePath.endsWith('.asar') ? originalFs : fs

    return new Promise((resolve, reject) => {
      const hash = crypto.createHash('sha256')
      const stream = fileSystem.createReadStream(filePath)

      stream.on('data', chunk => hash.update(chunk))
      stream.on('end', () => resolve(hash.digest('hex')))
      stream.on('error', err => {
        log.error(`计算文件 hash 失败: ${filePath}`, err)
        reject(err)
      })
    })
  }

  /**
   * 比较版本号
   */
  compareVersion(v1, v2) {
    const parts1 = v1.split('.').map(Number)
    const parts2 = v2.split('.').map(Number)

    for (let i = 0; i < 3; i++) {
      if (parts1[i] > parts2[i]) return 1
      if (parts1[i] < parts2[i]) return -1
    }
    return 0
  }

  /**
   * 递归复制目录
   */
  copyRecursive(source, target) {
    if (!fs.existsSync(target)) {
      fs.mkdirSync(target, { recursive: true })
    }

    const files = fs.readdirSync(source)

    files.forEach(file => {
      const sourcePath = path.join(source, file)
      const targetPath = path.join(target, file)

      if (fs.statSync(sourcePath).isDirectory()) {
        this.copyRecursive(sourcePath, targetPath)
      } else {
        fs.copyFileSync(sourcePath, targetPath)
      }
    })
  }

  /**
   * 清理临时文件
   */
  cleanupTemp() {
    try {
      if (originalFs.existsSync(this.tempDir)) {
        log.info(`清理临时目录: ${this.tempDir}`)
        originalFs.rmSync(this.tempDir, { recursive: true, force: true })
        originalFs.mkdirSync(this.tempDir, { recursive: true })
        log.info('临时目录清理完成')
      }
    } catch (error) {
      log.error('清理临时目录失败:', error)
      // 不抛出错误,允许继续执行
    }
  }

  /**
   * 重启应用
   */
  async restartApp() {
    try {
      log.info('准备重启应用...')

      // 1. 先停止 jike.exe 服务进程
      log.info('停止服务进程...')
      await this.stopServiceProcess()
      await this.sleep(1000) // 等待进程完全停止

      // 2. 重启 Electron 应用
      log.info('重启 Electron 应用...')
      app.relaunch() // 重新启动应用
      app.exit(0) // 退出当前应用
    } catch (error) {
      log.error('重启应用失败:', error)
      // 即使出错也尝试重启
      app.relaunch()
      app.exit(0)
    }
  }

  /**
   * 发送进度到渲染进程
   */
  sendProgress(status, message, data = {}) {
    if (!this.mainWindow) {
      log.error('[热更新] mainWindow 不存在，无法发送进度')
      return
    }

    if (this.mainWindow.isDestroyed()) {
      log.error('[热更新] mainWindow 已销毁，无法发送进度')
      return
    }

    const payload = {
      status,
      message,
      ...data
    }

    this.mainWindow.webContents.send('hot-update-progress', payload)
  }
}

module.exports = HotUpdateManager
