const { Menu, Tray, app, shell } = require('electron')
const AutoLaunch = require('auto-launch')
const path = require('path')
const store = require('electron-store')
const { name, cname } = require('../package.json')
module.exports = function (mainWin) {
  const storeConfig = new store()
  let autoLauncher = new AutoLaunch({
    name: name,
    path: app.getPath('exe')
  })
  let tray
  let isChecked = false // 状态变量
  const restartApp = () => {
    app.relaunch() // 重新启动应用
    app.exit(0)
  }

  const createTray = () => {
    tray = new Tray(path.join(__dirname, 'icon.png'))
    updateTray()
  }
  const updateTray = () => {
    const contextMenu = Menu.buildFromTemplate([
      {
        label: '开机自启动',
        type: 'checkbox',
        checked: isChecked,
        click: menuItem => {
          isChecked = menuItem.checked
          storeConfig.set('powering', isChecked)
          if (isChecked) {
            autoLauncher.enable()
          } else {
            autoLauncher.disable()
          }
          updateTray()
        }
      },
      {
        label: '隐藏所有窗口',
        click: () => {
          mainWin.hide()
        }
      },
      // {
      //   label: '重启客户端',
      //   click: () => {
      //     restartApp()
      //   }
      // },
      {
        label: '打开服务端日志文件',
        click: () => {
          shell.openPath(path.join(app.getPath('appData'), 'jike', 'logs'))
        }
      },
      {
        label: '打开客户端日志文件',
        click: () => {
          shell.openPath(path.join(app.getPath('appData'), name, 'logs'))
        }
      },
      {
        label: '退出客户端',
        click: () => {
          app.quit()
        }
      }
    ])

    tray.setToolTip(cname)
    tray.setContextMenu(contextMenu)

    tray.on('click', () => {
      mainWin.isVisible() ? mainWin.hide() : mainWin.show()
    })
  }
  const init = () => {
    isChecked = storeConfig.get('powering')
  }
  init()
  return {
    createTray
  }
}
