const { contextBridge, ipcRenderer } = require('electron')

contextBridge.exposeInMainWorld('heynovaDesktop', {
  isElectron: true,
  windowControl: (action) => ipcRenderer.invoke('window-control', action),
})
