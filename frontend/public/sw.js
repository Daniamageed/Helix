self.addEventListener('notificationclick', (event) => {
  event.notification.close()
  event.waitUntil(
    self.clients.matchAll({ type: 'window', includeUncontrolled: true }).then((clients) => {
      const app = clients.find((client) => 'focus' in client)
      return app ? app.focus() : self.clients.openWindow('/')
    }),
  )
})
