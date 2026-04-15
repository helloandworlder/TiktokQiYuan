const { autoUpdater } = require('electron-updater')
const { ipcMain, app } = require('electron')
const { build } = require('../package.json')
const log = require('electron-log/main')
const { exitService } = require('./service')()
module.exports = function (mainWin) {
  function sleep(ms) {
    return new Promise(resolve => setTimeout(resolve, ms))
  }
  const checkUpdate = async () => {
    autoUpdater.autoDownload = false // 自动下载

    autoUpdater.autoInstallOnAppQuit = false // 应用退出后自动安装
    if (!app.isPackaged) {
      autoUpdater.forceDevUpdateConfig = true
      autoUpdater.setFeedURL(build.publish[0].url)
    }
    const checkForUpdatesAndNotify = async () => {
      // 检测是否有更新包并通知
      return autoUpdater.checkForUpdatesAndNotify().catch(e => e)
    }

    // 监听渲染进程的 install 事件，触发退出应用并安装
    ipcMain.on('soft-install', async () => {
      await exitService()
      autoUpdater.quitAndInstall()
      app.exit(0)
    })
    /**下载最新版本 */
    ipcMain.on('soft-download', async () => {
      autoUpdater.downloadUpdate()
    })
    ipcMain.on('check-soft', async () => {
      checkForUpdatesAndNotify()
    })

    autoUpdater.on('update-available', _info => {
      mainWin.webContents.send('soft-version', { message: '存在新版本', code: 200, data: _info })
      log.info(`有新版本需要更新:${JSON.stringify(_info)}`)
    })

    autoUpdater.on('update-not-available', _info => {
      mainWin.webContents.send('soft-version', { message: '你的版本已经最新了哦~', code: 200, data: null })
      log.info(`无需更新:${JSON.stringify(_info)}`)
    })
    autoUpdater.on('error', error => {
      mainWin.webContents.send('soft-version', { message: '你的版本已经最新了哦~', code: 200, data: null })
      log.error('升级文件下载出错:' + error.name + ',' + error.message + ',' + error.stack)
    })
    autoUpdater.on('download-progress', async prog => {
      log.info(`升级文件下载中:`, prog)
      mainWin.webContents.send('soft-download-progress', {
        speed: Math.ceil(prog.bytesPerSecond / 1000), // 网速
        percent: Math.ceil(prog.percent) // 百分比
      })
    })
    autoUpdater.on('update-downloaded', _info => {
      log.info(`升级文件下载结束`)
      mainWin.webContents.send('soft-downloaded', '')
    })
  }
  checkUpdate()
}
