import { defineConfig } from '@playwright/test'

export default defineConfig({ testDir: './tests/unit', outputDir: './test-results/unit', workers: 1, reporter: 'list' })
