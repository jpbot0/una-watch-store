// Populate a fresh checkout without touching an existing local catalog.
import {existsSync} from 'node:fs'
import {execFileSync, spawnSync} from 'node:child_process'
import {fileURLToPath} from 'node:url'

const root = fileURLToPath(new URL('../', import.meta.url))
const upstream = 'https://github.com/jpbot0/una-watch-store.git'
const branch = 'refs/heads/catalog-data'
const saved = 'refs/remotes/origin/catalog-data'
const available = ref => spawnSync('git', ['cat-file', '-e', ref + ':data/apps.json'],
  {cwd:root, stdio:'ignore'}).status === 0
const git = (...args) => execFileSync('git', args, {cwd:root, stdio:'inherit'})

if (!existsSync(new URL('../data/', import.meta.url))) {
  let source = saved
  if (!available(saved)) {
    // A new fork may only have main. Seed it from the public project.
    const check = spawnSync('git', ['ls-remote', '--exit-code', '--heads', 'origin', branch],
      {cwd:root, stdio:'ignore'})
    if (check.status !== 0 && check.status !== 2) throw new Error('Cannot check origin for catalog-data')
    git('fetch', '--no-tags', '--depth=1', check.status === 2 ? upstream : 'origin', branch)
    source = 'FETCH_HEAD'
    if (!available(source)) throw new Error('Missing catalog on catalog-data')
  }
  git('restore', '--source=' + source, '--worktree', '--', 'data')
  console.log('Restored local catalog from ' + source)
}
