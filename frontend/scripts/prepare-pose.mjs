import { cp, mkdir } from 'node:fs/promises'

const publicPose = new URL('../public/pose/', import.meta.url)
await mkdir(publicPose, { recursive: true })
await cp(new URL('../node_modules/@mediapipe/tasks-vision/wasm/', import.meta.url),
  new URL('wasm/', publicPose), { recursive: true })
