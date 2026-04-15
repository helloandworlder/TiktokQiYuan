const axios = require('axios')
const { exec } = require('child_process')
const { baseUrl } = require('../package.json')

module.exports = function () {
  function sleep(ms) {
    return new Promise(resolve => setTimeout(resolve, ms))
  }
  const exitService = async () => {
    await new Promise(resolve => {
      axios
        .get(`${baseUrl}/account/quit`, {
          timeout: 300
        })
        .catch(() => {
          resolve(true)
        })
    })

    await sleep(500)
    try {
      if (process.platform == 'darwin') {
        exec('pkill -9 jike')
      } else {
        exec('taskkill /im jike.exe /f')
      }
    } catch (e) {}
    await sleep(500)
  }
  return {
    exitService
  }
}
