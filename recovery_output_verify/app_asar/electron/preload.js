const { contextBridge, ipcRenderer } = require('electron')
// 所有Node.js API都可以在预加载过程中使用。
// 它拥有与Chrome扩展一样的沙盒。
window.addEventListener('DOMContentLoaded', () => {
  const replaceText = (selector, text) => {
    const element = document.getElementById(selector)
    if (element) element.innerText = text
  }

  for (const dependency of ['chrome', 'node', 'electron']) {
    replaceText(`${dependency}-version`, process.versions[dependency])
  }
})

contextBridge.exposeInMainWorld('electron', {
  setProxy: option => ipcRenderer.invoke('setProxy', option),
  softInstall: () => ipcRenderer.invoke('soft-install'),
  getSession: () => ipcRenderer.invoke('getSession'),
  setSession: option => ipcRenderer.invoke('setSession', option),
  clearCookies: data => ipcRenderer.invoke('clearCookies', data),
  removeSession: url => ipcRenderer.invoke('removeSession', url),
  ipcRenderer: {
    send: ipcRenderer.send,
    on: ipcRenderer.on.bind(ipcRenderer),
    invoke: ipcRenderer.invoke.bind(ipcRenderer),
    off: ipcRenderer.removeAllListeners.bind(ipcRenderer)
  },
  openFile: option => ipcRenderer.invoke('dialog:openFile', option),
  openDirectory: () => ipcRenderer.invoke('dialog:openDirectory'),
  // 窗口管理 API
  createWindow: options => ipcRenderer.invoke('create-window', options),
  closeWindow: windowId => ipcRenderer.invoke('close-window', windowId),
  closeAllWindows: () => ipcRenderer.invoke('close-all-windows')
})
contextBridge.exposeInMainWorld('httpClient', {
  create: option => ipcRenderer.invoke('http:create', option),
  get: option => ipcRenderer.invoke('http:get', option),
  post: option => ipcRenderer.invoke('http:post', option)
})
