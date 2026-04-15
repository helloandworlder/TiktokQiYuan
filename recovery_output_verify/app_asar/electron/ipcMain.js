const { app, ipcMain, dialog, shell, session } = require('electron')
var path = require('path')
const { cmdFindPidList, executeCommand, getFilePath } = require('./utils')
const fs = require('fs')
const { spawn, exec, spawnSync } = require('child_process')
const logInfo = require('electron-log/main')

// 延迟引入，避免循环依赖
let mainModule = null
const getMainModule = () => {
  if (!mainModule) {
    mainModule = require('./main')
  }
  return mainModule
}

module.exports = function (mainWin) {
  //注册钩子
  //文件
  async function handleFileOpen(option) {
    let multiSelections = option.multiSelections
    let properties = ['openFile']
    if (option.multiSelections) {
      properties.push('multiSelections')
      delete option.multiSelections
    }
    const { canceled, filePaths } = await dialog.showOpenDialog({ properties, ...option })
    if (canceled) {
      return
    } else {
      return multiSelections ? filePaths : filePaths[0] // 返回文件名给渲染进程
    }
  }
  ipcMain.handle('setProxy', (event, obj) => {
    const ses = session.fromPartition('channels')
    ses.setProxy(obj)

    return true
  })
  ipcMain.handle('getSession', url => {
    const ses = session.fromPartition('channels')

    return ses.cookies.get({ url })
  })
  /**清除cookies */
  const clearStorageData = (partition = null) => {
    const ses = session.fromPartition(partition ? partition : 'channels')
    ses
      .clearStorageData({
        storages: ['cookies', 'local_storage', 'shader_cache', 'websql', 'indexed_db']
      })
      .then(() => {
        console.log('Cookies cleared')
      })
      .catch(error => {
        console.error('Error clearing cookies:', error)
      })
  }
  ipcMain.handle('clearCookies', (_event, data) => {
    console.log('获取地址', data)
    if (data != undefined) {
      clearStorageData(data.partition)
    } else {
      clearStorageData()
    }
  })
  ipcMain.handle('removeSession', url => {
    const ses = session.fromPartition('channels')
    ses.cookies.get({ url }).then(result => {
      result.forEach(cookie => {
        ses.cookies.remove(cookie.url, cookie.name, error => {
          if (error) console.error(error)
        })
      })
    })
  })
  ipcMain.handle('setSession', async (_event, data) => {
    logInfo.info('设置ck', data)
    let ses
    let cookies
    if (data.partition) {
      cookies = data.cookies
      ses = session.fromPartition(data.partition)
    } else {
      ses = session.fromPartition('channels')
      cookies = data
    }

    let allSetting = []
    if (data.partition) {
      clearStorageData(data.partition)
    } else {
      clearStorageData()
    }
    await new Promise(resolve =>
      setTimeout(() => {
        resolve()
      }, 100)
    )
    cookies.forEach(cookie => {
      allSetting.push(
        ses.cookies
          .set(cookie)
          .then(e => {
            return true
          })
          .catch(e => {
            console.log('err', cookie.domain, e)
            return false
          })
      )
    })
    return Promise.all(allSetting)
      .then(e => {
        console.log(888, e)
      })
      .catch(e => {
        console.log(999, e)
      })
  })
  //文件夹
  async function handleOpenDirectory() {
    const { canceled, filePaths } = await dialog.showOpenDialog({ properties: ['openDirectory'] })
    if (canceled) {
      return
    } else {
      return filePaths[0] // 返回文件名给渲染进程
    }
  }

  ipcMain.handle('dialog:openFile', (event, option) => {
    return handleFileOpen(option)
  })
  ipcMain.handle('dialog:openDirectory', handleOpenDirectory)

  const getMainAppPath = () => {
    let app_path
    if (process.platform == 'darwin') {
      if (app.isPackaged) {
        app_path = path.resolve(__dirname, '../../../service')
      } else {
        app_path = path.resolve(__dirname, '../app')
      }
    } else {
      if (app.isPackaged) {
        app_path = path.join(path.dirname(app.getPath('exe')), '/service/')
      } else {
        app_path = path.join(process.cwd(), '/app/')
      }
    }
    return app_path
  }

  function log(text) {
    logInfo.info(text)
  }

  /**消息处理 */
  const messageHandle = () => {
    //校验服务是否已启动
    ipcMain.on('verify-service', event => {
      //发送到页面端，是否已经启动
      cmdFindPidList('jike', (pidS, appNames) => {
        if (appNames.filter(name => name === 'jike').length > 1) {
          console.log('ok')
          mainWin.webContents.send('verify-service-status', 'ok')
        } else {
          mainWin.webContents.send('verify-service-status', 'no')
          console.log('no')
        }
      })
    })

    //验证激活码
    ipcMain.on('verify-license', event => {
      let message = ''
      if (process.platform == 'darwin') {
        message = executeCommand('/bin/sh', [path.join(getMainAppPath(), 'get_expired_check.sh')])
      } else {
        message = executeCommand('cmd.exe', ['/c', path.join(getMainAppPath(), 'get_expired_check.bat')])
      }
      mainWin.webContents.send('verify-license-message', message)
    })

    //获取机器码
    ipcMain.on('get-machine-code', event => {
      let message = ''
      if (process.platform == 'darwin') {
        message = executeCommand('/bin/sh', [path.join(getMainAppPath(), 'get_device_fingerprint.sh')])
      } else {
        message = executeCommand('cmd.exe', ['/c', path.join(getMainAppPath(), 'get_device_fingerprint.bat')])
      }
      mainWin.webContents.send('machine-code-message', message)
    })

    //获取写入激活码
    ipcMain.on('write-license', (event, data) => {
      let filePath = path.join(getMainAppPath(), 'license.lic')
      if (fs.existsSync(filePath)) {
        // 如果存在，则删除文件
        fs.unlinkSync(filePath)
      }
      fs.writeFileSync(filePath, data, 'utf-8')
      let message = ''
      if (process.platform == 'darwin') {
        message = executeCommand('/bin/sh', [path.join(getMainAppPath(), 'get_expired_check.sh')])
      } else {
        message = executeCommand('cmd.exe', ['/c', path.join(getMainAppPath(), 'get_expired_check.bat')])
      }
      mainWin.webContents.send('write-license-message', message)
    })
    ipcMain.on('open-url', (event, url) => {
      shell.openExternal(url)
    })
    ipcMain.on('open-directory', (event, dirPath) => {
      shell.openPath(dirPath)
    })
    //打开文件
    ipcMain.on('open-file', (event, filePath) => {
      shell.openPath(filePath)
    })
    // 创建子窗口
    ipcMain.handle('create-window', (event, options) => {
      const { createChildWindow } = getMainModule()
      const windowId = createChildWindow(options)
      return windowId
    })

    // 关闭子窗口
    ipcMain.handle('close-window', (event, windowId) => {
      const { closeChildWindow } = getMainModule()
      closeChildWindow(windowId)
      return true
    })

    // 关闭所有子窗口
    ipcMain.handle('close-all-windows', () => {
      const { closeAllChildWindows } = getMainModule()
      closeAllChildWindows()
      return true
    })

    //启动服务器
    ipcMain.on('start-app-service', (event, data) => {
      try {
        let ls
        if (process.platform == 'darwin') {
          ls = exec(path.join(getMainAppPath(), 'jike'))
        } else {
          let command = path.join(getMainAppPath(), 'jike.exe')
          command = JSON.stringify(command) // 使用 JSON.stringify() 来转义特殊字符
          // exec(command, { maxBuffer: 1024 * 1024 * 100 }, (error, stdout, stderr) => {
          //   if (error) {
          //     log(`exec error: ${error.message}`)
          //   } else {
          //     log(`stdout: ${stdout}`)
          //     log(`stderr: ${stderr}`)
          //   }
          // })

          const child = spawn(command, [], { shell: true });
          child.stdout.on('data', (data) => {
            log(`stdout: ${data}`);
          });
          child.stderr.on('data', (data) => {
            log(`stderr: ${data}`);
          });
          child.on('close', (code) => {
            log(`子进程退出码：${code}`);
          });
        }

        // if (process.platform == 'darwin') {
        //   mainWin.webContents.send('start-app-service-message', '执行成功')
        // }
        // ls.stdout.on('data', () => mainWin.webContents.send('start-app-service-message', '执行成功'))
        // ls.stderr.on('data', data => {
        //   console.error(`pstderr: ${data}`)
        // })
        // ls.on('close', code => {
        //   console.log(`子进程退出码：${code}`)
        // })
        setTimeout(() => {
          mainWin.webContents.send('start-app-service-message', '执行成功')
        }, 2000)
      } catch (ex) {
        console.log('11111111111111111error ', ex)
        mainWin.webContents.send('start-app-service-message', '执行失败')
      }
    })
  }

  return {
    messageHandle
  }
}
