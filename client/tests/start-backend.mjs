import { spawn } from 'node:child_process'
import { mkdtempSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { fileURLToPath } from 'node:url'

const server = fileURLToPath(new URL('../../server/', import.meta.url))
const data = mkdtempSync(join(tmpdir(), 'darkline-e2e-'))
const python = process.env.DARKLINE_TEST_PYTHON || join(server, '.venv', process.platform === 'win32' ? 'Scripts/python.exe' : 'bin/python')
const child = spawn(python, ['-m', 'uvicorn', 'tests.e2e_server:app', '--host', '127.0.0.1', '--port', '8100'], {
  cwd: server,
  stdio: 'inherit',
  env: { ...process.env, DARKLINE_DEV_ORIGIN: 'http://127.0.0.1:3100', DARKLINE_DATA_DIR: data, DATABASE_URL: `sqlite+aiosqlite:///${join(data, 'game.db')}`, LLM_API_KEY: '', OPENAI_API_KEY: '', DEEPSEEK_API_KEY: '' },
})
child.on('error', error => { console.error(error.message); process.exitCode = 1 })
child.on('exit', code => { process.exitCode = code ?? 1 })
