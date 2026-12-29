export default {
  build:{rollupOptions:{output:{manualChunks:{translations:['./phrases.json']}}}},
  server:{proxy:{'/api':{target:'http://127.0.0.1:8000',ws:true}}}}
