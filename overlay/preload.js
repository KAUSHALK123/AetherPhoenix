const { contextBridge, ipcRenderer } = require('electron');

contextBridge.exposeInMainWorld('overlayAPI', {
  getConfig: () => ipcRenderer.invoke('overlay:config'),
  setExpanded: (flag) => ipcRenderer.send('overlay:resize', flag),
  allowFocus: (flag) => ipcRenderer.send('overlay:allow-focus', flag),
  onFocusInput: (cb) => ipcRenderer.on('overlay:focus-input', () => cb()),
  onEmergencyStopped: (cb) => ipcRenderer.on('overlay:stopped', () => cb()),
});
