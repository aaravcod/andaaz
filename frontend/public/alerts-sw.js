self.addEventListener('install', event => event.waitUntil(self.skipWaiting()))
self.addEventListener('activate', event => event.waitUntil(self.clients.claim()))

self.addEventListener('push', event => {
  const data=event.data?.json() || {}
  event.waitUntil(self.registration.showNotification('Andaaza', {
    icon:'/notification.png',
    body:data.body || 'Open Andaaza to check your notifications.',
    tag:'andaaza-'+data.id
  }))
})

self.addEventListener('notificationclick', event => {
  event.notification.close()
  event.waitUntil((async()=>{
    const windows=await self.clients.matchAll({type:'window',includeUncontrolled:true})
    const tab=windows.find(client=>new URL(client.url).pathname==='/')
    if(tab){
      await tab.focus()
      tab.postMessage('andaaza-open-alerts')
    }else await self.clients.openWindow('/#notifications')
  })())
})
