import { describe, expect, it } from 'vitest'
import api from '../src/services/api.js'
import viteConfig from '../vite.config.js'

describe('dashboard API connection', () => {
  it('uses the frontend origin for API requests in development', () => {
    expect(api.defaults.baseURL).toBe('/api')
  })

  it('proxies API requests to the local FastAPI server', () => {
    expect(viteConfig.server.proxy['/api']).toMatchObject({
      target: 'http://127.0.0.1:8003',
      changeOrigin: true,
    })
  })
})
