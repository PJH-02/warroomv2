import { readdirSync, realpathSync, rmSync } from 'node:fs'
import { dirname, join, relative, resolve } from 'node:path'
import { spawnSync } from 'node:child_process'
import { fileURLToPath } from 'node:url'

const root = resolve(dirname(fileURLToPath(import.meta.url)), '..')
const target = resolve(root, '.tmp', 'web-tests')
if (relative(root, target) !== join('.tmp', 'web-tests')) throw new Error('Unsafe test output directory')
try {
  const resolvedTarget = realpathSync(target)
  if (resolvedTarget !== target) throw new Error('Test output must not be a symlink or junction')
} catch (error) { if (error.code !== 'ENOENT') throw error }
rmSync(target, { recursive: true, force: true })
const compiled = spawnSync(process.execPath, [join(root, 'node_modules', 'typescript', 'bin', 'tsc'), '-p', 'tsconfig.test.json'], { cwd: root, stdio: 'inherit' })
if (compiled.error) throw compiled.error
if (compiled.status !== 0) process.exit(compiled.status ?? 1)
const tests = readdirSync(join(root, 'test')).filter((name) => name.endsWith('.test.mjs')).sort().map((name) => join(root, 'test', name))
const result = spawnSync(process.execPath, ['--test', ...tests], { cwd: root, stdio: 'inherit' })
if (result.error) throw result.error
process.exit(result.status ?? 1)
