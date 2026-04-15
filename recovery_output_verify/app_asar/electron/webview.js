const { ipcMain, session, webContents } = require('electron')
const https = require('https')

// 使用动态导入替代require('node-fetch')
let fetch
import('node-fetch')
  .then(module => {
    fetch = module.default
  })
  .catch(err => {
    console.error('Failed to import node-fetch:', err)
  })

module.exports = mainWin => {
  let currentPlatform = {
    userInfoAction: '',
    httpReferrer: '',
    platformType: ''
  }
  let openIntercept = false
  const getSession = url => {
    const ses = session.fromPartition(currentPlatform.platformType)
    return url ? ses.cookies.get({ url }) : session.defaultSession.cookies.get({})
  }
  // /**清除cookies */
  // const clearStorageData = () => {
  //   const ses = session.fromPartition(currentPlatform.platformType)
  //   ses
  //     .clearStorageData({
  //       storages: ['cookies']
  //     })
  //     .then(() => {
  //       console.log('Cookies cleared')
  //     })
  //     .catch(error => {
  //       console.error('Error clearing cookies:', error)
  //     })
  // }
  // const removeSession = url => {
  //   const ses = session.fromPartition(currentPlatform.platformType)
  //   ses.cookies.get({ url }).then(result => {
  //     result.forEach(cookie => {
  //       ses.cookies.remove(cookie.url, cookie.name)
  //     })
  //   })
  // }
  ipcMain.on('set-current-platform', (_event, data) => {
    if (data) {
      currentPlatform.userInfoAction = data.userInfoAction
      currentPlatform.httpReferrer = data.httpReferrer
      currentPlatform.platformType = data.value
      listensRequests()
      console.log('设置当前平台成功', currentPlatform)
    }
  })
  ipcMain.on('set-open-intercept', (_event, flag) => {
    openIntercept = flag
  })

  ipcMain.on('set-webview-request-header', (event, { webContentsId, cookie }) => {
    // const webContent = webContents.fromId(webContentsId)
    // if (!webContent) return
    // const ses = webContent.session
    const ses = session.fromPartition(webContentsId)
    console.log('webContent', ses)
    ses.webRequest.onBeforeSendHeaders((details, callback) => {
      console.log('我要修改请求头', cookie)
      details.requestHeaders['cookie'] = cookie
      callback({ requestHeaders: details.requestHeaders })
    })
  })

  const filter = { urls: ['<all_urls>'] }

  const listensRequests = () => {
    //请求头数据
    let requestHeaders = {}
    let requestPostData = {}
    // 拦截请求并保存头信息
    const ses = session.fromPartition(currentPlatform.platformType)
    ses.webRequest.onBeforeSendHeaders(filter, async (details, callback) => {
      requestHeaders = details.requestHeaders
      callback({ requestHeaders: details.requestHeaders })
    })
    // 拦截请求并保存头信息和POST数据
    ses.webRequest.onBeforeRequest(filter, (details, callback) => {
      if (details.method === 'POST') {
        if (details.uploadData && details.uploadData.length > 0) {
          const postData = details.uploadData[0]?.bytes?.toString()
          requestPostData = postData
        }
      }
      callback({ cancel: false })
    })
    ses.webRequest.onCompleted(filter, async details => {
      if (openIntercept && details.url.includes(currentPlatform.userInfoAction)) {
        // 确保fetch已加载
        if (!fetch) {
          console.error('fetch module not loaded yet')
          return
        }

        if (details.statusCode == 200 || details.statusCode == 201) {
          let cookieList = await getSession(currentPlatform.httpReferrer)
          const cookieString = cookieList.map(cookie => cookie.name + '=' + cookie.value).join(';')
          const agent = new https.Agent({
            rejectUnauthorized: false
          })
          requestHeaders.Cookie = cookieString
          let parameter = { method: details.method, headers: requestHeaders }
          if (details.method == 'POST') {
            parameter.body = requestPostData
            parameter.agent = agent
          }

          fetch(details.url, parameter)
            .then(response => response.arrayBuffer())
            .then(buffer => {
              const textDecoder = new TextDecoder('utf-8')
              const decodedText = textDecoder.decode(buffer)
              mainWin.webContents.send('auth-user-info', {
                url: details.url,
                cookies: cookieList,
                result: JSON.parse(decodedText),
                headers: requestHeaders,
                body: requestPostData
              })
            })
            .catch(error => console.error('Error fetching response:', error))
        }
      }
    })
  }
}
