'use strict'
const path = require('path')
const axios = require('axios')
const log = require('electron-log/main')
const { Menu, dialog } = require('electron')
const ipcMain = require('./ipcMain')
const checkUpdate = require('./checkUpdate')
const useTray = require('./tray')
const { app, BrowserWindow } = require('electron')
const { exitService } = require('./service')()
const webview = require('./webview')
const httpClient = require('./httpClient')
const HotUpdateManager = require('./hotUpdateManager')
let win
// 子窗口管理
const childWindows = new Map()
let childWindowId = 0
// 可选，初始化所有渲染器进程的日志记录器
log.initialize({ preload: true })
log.transports.console.format = '{h}:{i}:{s} {text}'
process.env['ELECTRON_DISABLE_SECURITY_WARNINGS'] = 'true'
const gotTheLock = app.requestSingleInstanceLock()
log.info('启动应用')
//主屏幕
function createWin() {
  // 创建浏览器窗口
  win = new BrowserWindow({
    fullscreen: false,
    useContentSize: true,
    width: 1366,
    height: 768,
    minWidth: 1024,
    minHeight: 768,
    icon: __dirname + '/rss.ico', // 图标的路径
    title: '加载中...',
    frame: true,
    webPreferences: {
      preload: path.join(__dirname, 'preload.js'),
      nodeIntegrationInWorker: true,
      nodeIntegration: true,
      contextIsolation: true,
      webSecurity: false,
      allowRunningInsecureContent: true,
      webviewTag: true
    }
  })
  // win.maximize()
  const URL = app.isPackaged
    ? path.join(__dirname, '../dist/index.html') // vite 构建后的静态文件地址
    : `http://localhost:${process.env.PORT || 4000}` // vite 启动的服务器地址
  app.isPackaged ? win?.loadFile(URL) : win?.loadURL(URL)

  if (!app.isPackaged) {
    //打开调试工具
    win.webContents.openDevTools()
  }
  // win.webContents.openDevTools()

  // 初始化选择文件，目录事件？
  const { messageHandle } = ipcMain(win)
  //消息监听
  messageHandle()
  // checkUpdate(win)  // 已弃用传统更新，使用热更新代替
  httpClient(win)
  // checkUpdate(win)  // 已弃用传统更新，使用热更新代替
  webview(win)
  const { createTray } = useTray(win)
  createTray()
  // 启动Web服务
  // startService()

  win.on('close', async e => {
    e.preventDefault() // 阻止默认行为

    let choice = dialog.showMessageBoxSync(win, {
      type: 'question',
      buttons: ['是', '否'],
      title: '确认',
      message: '你确认要退出应用吗？'
    })

    if (choice === 0) {
      win = null
      await exitService()
      app.exit(0)
    }
  })
  if (!gotTheLock) {
    app.exit(0)
  } else {
    app.on('second-instance', (_event, _commandLine, _workingDirectory) => {
      // 当运行第二个实例时,将会聚焦到win这个窗口
      if (win) {
        if (win.isMinimized()) win.restore()
        win.focus()
        win.show()
      }
    })
  }
}

/**
 * 创建子窗口（纯净模式，无框架布局）
 * @param {Object} options - 窗口配置
 * @param {string} options.path - 路由路径
 * @param {string} options.title - 窗口标题
 * @param {number} options.width - 窗口宽度
 * @param {number} options.height - 窗口高度
 * @returns {number} 窗口ID
 */
function createChildWindow(options = {}) {
  const { path: routePath = '/', title = '页面预览', width = 1200, height = 800 } = options

  childWindowId++
  const windowId = childWindowId

  const childWin = new BrowserWindow({
    width,
    height,
    minWidth: 800,
    minHeight: 600,
    icon: __dirname + '/rss.ico',
    title,
    frame: true,
    parent: null, // 独立窗口，不依附主窗口
    webPreferences: {
      preload: path.join(__dirname, 'preload.js'),
      nodeIntegrationInWorker: true,
      nodeIntegration: true,
      contextIsolation: true,
      webSecurity: false,
      allowRunningInsecureContent: true,
      webviewTag: true
    }
  })

  // 构建 URL，添加 pure=1 参数标识纯净模式
  const baseURL = app.isPackaged
    ? path.join(__dirname, '../dist/index.html')
    : `http://localhost:${process.env.PORT || 4000}`

  // 构建带 pure=1 参数的路径
  const pureParam = routePath.includes('?') ? '&pure=1' : '?pure=1'
  const hashPath = `${routePath}${pureParam}`

  log.info(`[主进程] 子窗口URL: baseURL=${baseURL}, hashPath=${hashPath}`)

  if (app.isPackaged) {
    childWin.loadFile(baseURL, { hash: hashPath })
  } else {
    const fullURL = `${baseURL}/#${hashPath}`
    log.info(`[主进程] 子窗口完整URL: ${fullURL}`)
    childWin.loadURL(fullURL)
    // 开发环境下打开控制台
    // childWin.webContents.openDevTools()
  }

  // 设置窗口标题
  childWin.setTitle(title)

  // 页面加载完成后再次设置标题（防止被 document.title 覆盖）
  childWin.webContents.on('did-finish-load', () => {
    childWin.setTitle(title)
  })

  // 存储窗口引用
  childWindows.set(windowId, childWin)

  // 窗口关闭时清理
  childWin.on('closed', () => {
    childWindows.delete(windowId)
  })

  log.info(`[主进程] 创建子窗口: id=${windowId}, path=${routePath}, title=${title}`)

  return windowId
}

/**
 * 关闭指定子窗口
 * @param {number} windowId - 窗口ID
 */
function closeChildWindow(windowId) {
  const childWin = childWindows.get(windowId)
  if (childWin && !childWin.isDestroyed()) {
    childWin.close()
  }
}

/**
 * 关闭所有子窗口
 */
function closeAllChildWindows() {
  childWindows.forEach((childWin) => {
    if (!childWin.isDestroyed()) {
      childWin.close()
    }
  })
  childWindows.clear()
}

// 导出子窗口相关函数供 ipcMain 使用
module.exports = { createChildWindow, closeChildWindow, closeAllChildWindows, getChildWindows: () => childWindows }

app.whenReady().then(() => {
  app.on('activate', () => {
    if (BrowserWindow.getAllWindows().length === 0) createWin()
  })
})

// Quit when all windows are closed, except on macOS. There, it's common
// for applications and their menu bar to stay active until the user quits
// explicitly with Cmd + Q.
app.on('window-all-closed', () => {
  try {
    if (process.platform == 'darwin') {
      exec('pkill -9 jike')
    } else {
      exec('taskkill /im jike.exe /f')
    }
  } catch (e) {}
  // stopService()
  // if (process.platform !== 'darwin')
  app.quit()
})

/*此处为安装vue-devtools 扩展,vue3的vue-devtools需要使用vue-devtools beta版本
 官方文档 http://www.electronjs.org/docs/tutorial/devtools-extension
 安装之后若提示警告，可更改vue-devtools项目中的manifest.json，删除掉与报错内容有关的内容即可
*/
// 热更新管理器实例（只创建一次）
let hotUpdateManager = null
let updateCheckInterval = null

app.on('ready', async () => {
  createWin()

  // 等待窗口加载完成后再初始化热更新（只监听一次）
  win.webContents.once('did-finish-load', () => {
    // 初始化热更新管理器（只创建一次）
    if (!hotUpdateManager) {
      hotUpdateManager = new HotUpdateManager(win)
    }

    // 首次启动：5秒后自动检查更新（给前端足够时间注册事件监听器）
    setTimeout(() => {
      log.info('[主进程] 检查更新...')
      hotUpdateManager.checkForUpdates().catch(err => {
        log.error('[主进程] 检查更新失败:', err)
      })
    }, 5000)

    // 定时检测：每6小时检查一次更新
    const SIX_HOURS = 6 * 60 * 60 * 1000 // 6小时 = 21600000毫秒
    updateCheckInterval = setInterval(() => {
      log.info('[主进程] 定时检查更新...')
      hotUpdateManager.checkForUpdates().catch(err => {
        log.error('[主进程] 检查更新失败:', err)
      })
    }, SIX_HOURS)
  })

  // 菜单模板设置
  let template = [
    {
      label: '用户',
      submenu: [{ label: '切换用户' }]
    },
    {
      label: '帮助',
      submenu: [
        {
          label: '控制台',
          click: () => {
            win.webContents.openDevTools({ mode: 'bottom' })
          }
        },
        {
          label: '结束进程',
          click: () => {
            stopService()
          }
        }
      ]
    }
  ]

  // 加载菜单
  let m = Menu.buildFromTemplate(template)
  // Menu.setApplicationMenu(m)

  Menu.setApplicationMenu(null)
})

// function log(win, text) {
//   win.webContents.executeJavaScript("console.log('" + text + "');")
// }

// In this file you can include the rest of your app's specific main process
// code. You can also put them in separate files and require them here.
/**
 * 启动服务
 */
const { spawn, exec } = require('child_process')

function startService() {
  let ls
  if (process.platform == 'darwin') {
    const args = []
    if (app.isPackaged) {
      args.push(path.join(path.resolve(__dirname, '../../../service'), 'start.sh'))
      args.push(path.resolve(__dirname, '../../../service'))
    } else {
      args.push(path.join(path.resolve(__dirname, '../app'), 'start.sh'))
      args.push(path.resolve(__dirname, '../jike'))
    }
    ls = spawn('/bin/sh', args)
  } else {
    let templateFilePath

    if (app.isPackaged) {
      templateFilePath = path.join(process.cwd(), '/service/', 'jike.exe')
    } else {
      templateFilePath = path.join(process.cwd(), '/app/', 'jike.exe')
    }
    ls = spawn(templateFilePath)
  }

  ls.stdout.on('data', data => {
    log(win, '666666666666')
  })
  ls.stderr.on('data', data => {
    console.log(`stderr: ${data}`)
  })
  ls.on('close', code => {
    console.log(`子进程退出码：${code}`)
  })
}

// 程序退出
app.on('before-quit', async () => {
  // 清理定时器
  if (updateCheckInterval) {
    clearInterval(updateCheckInterval)
    updateCheckInterval = null
  }

  await exitService()
})
