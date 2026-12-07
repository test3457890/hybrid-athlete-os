import { spawnSync } from 'node:child_process'

const platform = process.argv[2]
if (!['android', 'ios'].includes(platform)) throw new Error('Choose android or ios')
if (!process.env.VITE_API_BASE_URL) throw new Error('Set VITE_API_BASE_URL to your reachable HTTPS backend origin')

function run(command, args, env = process.env) {
  const result = spawnSync(command, args, { stdio: 'inherit', env, shell: process.platform === 'win32' })
  if (result.status !== 0) process.exit(result.status || 1)
}

run('npm', ['run', 'build'], { ...process.env, VITE_NATIVE_BUILD: '1' })
run('npx', ['cap', 'sync', platform])
run(process.execPath, ['scripts/native-permissions.mjs', platform])
