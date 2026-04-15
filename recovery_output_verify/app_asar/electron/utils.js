const { spawn, exec, spawnSync } = require('child_process')
const { app } = require('electron')
const { request } = require('http')
var path = require('path')
const os = require('os')
/**
 * 获取指定应用程序的PID | 只考虑win和linux
 * @param exeName
 */
function cmdFindPidList(exeName, callbackFun) {
  const cmd = process.platform === 'win32' ? `tasklist -V|findstr "${exeName}" ` : `ps aux | grep ${exeName}`
  let pids = []
  let appNames = []
  exec(cmd, (err, stdout, stderr) => {
    if (err) {
      callbackFun(pids, appNames)
      return
    }
    stdout.split('\n').filter(item => {
      const p = item.trim().split(/\s+/)
      // p[0] 应用程序名称  p[1] 应用程序PID

      if (p[0] && p[1]) {
        pids.push(p[1])
        appNames.push(p[0])
      }
    })
    callbackFun(pids, appNames)
  })
}
function getFilePath(name) {
  let pathName = ''
  if (app.isPackaged) {
    pathName = path.join(process.cwd(), '/service/', name)
  } else {
    pathName = path.join(process.cwd(), '/app/', name)
  }
  return pathName
}

/**
 * 执行本地命令
 * @param command
 * @param args
 * @returns {string}
 */
function executeCommand(command, args) {
  let msg = ''
  try {
    console.log(command, args, '1111111111')
    let result = spawnSync(command, args)
    console.log(result, 'cccccccccccccccc')
    if (process.platform == 'darwin') {
      msg = result.stdout.toString()
    } else {
      let allMsg = result.stdout
          .toString()
          .split(os.EOL)
          .filter(e => e.length > 0)
      msg = allMsg[allMsg.length - 1]
    }

    console.log(3333, msg)
  } catch (error) {
    console.log(error, 'cccccccccdddddddddddccccccc')
    msg = '没有找到文件'
  }
  return msg
}

// if (process.platform == 'darwin') {
//   const args = []
//   if (app.isPackaged) {
//     args.push(path.join(path.resolve(__dirname, '../../../service'), 'start.sh'))
//     args.push(path.resolve(__dirname, '../../../service'))
//   } else {
//     args.push(path.join(path.resolve(__dirname, '../app'), 'start.sh'))
//     args.push(path.resolve(__dirname, '../app'))
//   }
//   ls = spawn('/bin/sh', args)
// } else {
//   let templateFilePath
//
//   if (app.isPackaged) {
//     templateFilePath = path.join(process.cwd(), '/service/', 'video_channels.exe')
//   } else {
//     templateFilePath = path.join(process.cwd(), '/app/', 'video_channels.exe')
//   }
//   ls = spawn(templateFilePath)
// }

module.exports = {
  cmdFindPidList,
  executeCommand,
  getFilePath
}
