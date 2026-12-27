const label = document.querySelector('#status');
document.querySelector('#title').textContent = 'Exact shot measurements ' + chrome.runtime.getManifest().version;
async function request(action) {
  try {const result = await chrome.runtime.sendMessage({action}); label.textContent = result.error || result.status;}
  catch(error) {label.textContent = error.message;}
}
document.querySelector('#start').addEventListener('click', () => request('start'));
document.querySelector('#stop').addEventListener('click', () => request('stop'));
document.querySelector('#probe').addEventListener('click', () => request('probe-tab-input'));
document.querySelector('#pullprobe').addEventListener('click', () => request('probe-pull-cancel'));
request('status');
setInterval(() => request('status'), 1000);
