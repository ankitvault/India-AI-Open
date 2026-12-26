import {cpSync, writeFileSync} from 'node:fs'
const api = new URL(process.env.VITE_API_URL || 'https://india-ai-open-3q8y.onrender.com')
cpSync('web', 'dist', {recursive:true})
writeFileSync('dist/config.js', 'window.API_URL = ' + JSON.stringify(api.origin))
