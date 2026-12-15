const { app, BrowserWindow, Tray, Menu, ipcMain, nativeImage } = require('electron')
const { spawn } = require('child_process')
const crypto = require('crypto')
const path = require('path')
const readline = require('readline')

const ROOT_DIR = path.resolve(__dirname, '..', '..')
const PYTHON_EXE = path.join(ROOT_DIR, '.venv', 'Scripts', 'python.exe')
const ICON_PATH = path.join(ROOT_DIR, 'assets', 'logo.ico')
const LOGO_PNG = path.join(ROOT_DIR, 'main_logo.png')

let mainWindow = null
let tray = null
let backendProc = null
let backendUrl = ''

const gotLock = app.requestSingleInstanceLock()
if (!gotLock) {
  app.quit()
}

function startPythonBackend() {
  return new Promise((resolve) => {
    const token = crypto.randomBytes(18).toString('hex')
    backendProc = spawn(
      PYTHON_EXE,
      ['-m', 'heynova.web_host', '--api-only', '--port', '18790', '--token', token],
      {
        cwd: ROOT_DIR,
        stdio: ['ignore', 'pipe', 'pipe'],
        windowsHide: true,
      }
    )

    const rl = readline.createInterface({ input: backendProc.stdout })
    const timer = setTimeout(() => {
      resolve(`http://127.0.0.1:18790/index.html?api_port=18790&token=${encodeURIComponent(token)}`)
    }, 6000)

    rl.on('line', (line) => {
      try {
        const msg = JSON.parse(line.trim())
        if (msg.event === 'ready' && msg.url) {
          clearTimeout(timer)
          resolve(msg.url)
        }
      } catch {
        // ignore log lines
      }
    })
  })
}

function createWindow(startUrl) {
  mainWindow = new BrowserWindow({
    width: 1360,
    height: 840,
    minWidth: 1120,
    minHeight: 700,
    frame: false,
    backgroundColor: '#000000',
    icon: ICON_PATH,
    title: 'HeyNova',
    show: false,
    webPreferences: {
      preload: path.join(__dirname, 'preload.cjs'),
      contextIsolation: true,
      nodeIntegration: false,
      backgroundThrottling: false,
    },
  })

  mainWindow.once('ready-to-show', () => {
    mainWindow?.show()
  })

  void mainWindow.loadURL(startUrl)
  mainWindow.on('close', (ev) => {
    if (!app.isQuitting) {
      ev.preventDefault()
      mainWindow?.hide()
    }
  })
}

function createTray() {
  const icon = nativeImage.createFromPath(LOGO_PNG).resize({ width: 18, height: 18 })
  tray = new Tray(icon)
  tray.setToolTip('HeyNova — Local Ollama + Stonic Engine')
  tray.setContextMenu(
    Menu.buildFromTemplate([
      { label: 'Show HeyNova', click: () => mainWindow?.show() },
      { label: 'Hide Window', click: () => mainWindow?.hide() },
      { type: 'separator' },
      {
        label: 'Quit HeyNova',
        click: () => {
          app.isQuitting = true
          app.quit()
        },
      },
    ])
  )
  tray.on('double-click', () => mainWindow?.show())
}

ipcMain.handle('window-control', (_ev, action) => {
  if (!mainWindow) return { ok: false }
  if (action === 'window_minimize') mainWindow.minimize()
  else if (action === 'window_maximize') {
    mainWindow.isMaximized() ? mainWindow.unmaximize() : mainWindow.maximize()
  } else if (action === 'window_close') mainWindow.hide()
  return { ok: true }
})

app.whenReady().then(async () => {
  backendUrl = await startPythonBackend()
  createWindow(backendUrl)
  createTray()
})

app.on('second-instance', () => {
  if (mainWindow) {
    if (!mainWindow.isVisible()) mainWindow.show()
    mainWindow.focus()
  }
})

app.on('before-quit', () => {
  app.isQuitting = true
  if (backendProc && !backendProc.killed) {
    try {
      backendProc.kill()
    } catch {
      // ignore
    }
  }
})
