const axios = require('axios')
const { ipcMain } = require('electron')

function cookiesToHeader(cookies) {
  if (!cookies || !Array.isArray(cookies)) return ''
  return cookies.map(cookie => `${cookie.name}=${cookie.value}`).join('; ')
}

async function fetchWithCookies(cookiesArray, url, method = 'get', data = {}) {
  try {
    const headers = {
      'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36',
      'Content-Type': 'application/json'
    }
    if (cookiesArray) {
      const cookieHeader = cookiesToHeader(cookiesArray)
      headers['Cookie'] = cookieHeader
    }

    const response = await axios({
      method,
      url,
      data,
      headers
    })

    // 返回实际数据而不是整个响应对象
    return {
      success: true,
      data: response.data,
      status: response.status
    }
  } catch (error) {
    console.error('请求失败:', error.response?.status || error.message)
    // 返回错误信息供前端处理
    return {
      success: false,
      error: error.message,
      status: error.response?.status,
      statusText: error.response?.statusText
    }
  }
}

module.exports = function (mainWin) {
  // 创建请求（示例实现）
  ipcMain.handle('http:create', async (event, { baseURL, cookies } = {}) => {
    if (!baseURL) {
      return { success: false, error: '缺少baseURL参数' }
    }
    return await fetchWithCookies(cookies, baseURL, 'post')
  })

  // GET请求处理
  ipcMain.handle('http:get', async (event, { baseURL, cookies } = {}) => {
    const requestCookies = cookies
    const url = baseURL

    return await fetchWithCookies(requestCookies, url, 'post')
  })

  // POST请求处理
  ipcMain.handle('http:post', async (event, { baseURL, cookies, data } = {}) => {
    if (!baseURL) {
      return { success: false, error: '缺少baseURL参数' }
    }

    return await fetchWithCookies(cookies, baseURL, 'post', data)
  })
}
