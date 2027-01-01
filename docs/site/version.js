// Shows the newest release. Without one, or without an answer, the page keeps its own words and the link to the releases.
fetch('https://api.github.com/repos/demarrid/Vision/releases/latest', {referrerPolicy: 'no-referrer'})
  .then(reply => reply.ok ? reply.json() : null)
  .then(release => {
    const setup = release && release.assets.find(file => file.name.endsWith('win-Setup.exe'));
    if (!setup || !setup.browser_download_url.startsWith('https://github.com/demarrid/Vision/releases/download/')) return;
    const get = document.getElementById('get');
    get.href = setup.browser_download_url;
    get.textContent = 'Download for Windows';
    document.getElementById('version').textContent = `Version ${release.tag_name.replace(/^v/, '')}, ${(setup.size / 1e9).toFixed(1)} GB`;
  })
  .catch(() => {});
