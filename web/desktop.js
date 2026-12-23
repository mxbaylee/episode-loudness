'use strict'

window.processFile = async function(file) {
  if (file.size > 2 ** 30) throw Error('Choose a recording up to 1 GiB and 3 hours.')
  $('busy').querySelector('span').textContent = 'Analyzing locally. Long recordings can take several minutes.'
  const response = await fetch('/analyze?name=' + encodeURIComponent(file.name), { method: 'POST', body: file })
  const result = await response.json()
  if (!response.ok || !result.id) throw Error(result.error || 'Could not analyze this file.')
  await loadLibrary(result.id)
}
