import { useState } from 'react'
import { useLanguage } from '../i18n'
import { Toggle } from './ui'

type Permission = NotificationPermission | 'unsupported'

const current = (): Permission =>
  window.isSecureContext && 'Notification' in window ? Notification.permission : 'unsupported'

const hints: Record<Permission, string> = {
  granted: 'Works while Healix is open in this browser.',
  default: 'Works while Healix is open in this browser.',
  denied: 'Blocked in your browser settings.',
  unsupported: 'This browser needs a secure (HTTPS) address for notifications.',
}

export default function NotificationToggle() {
  const { t } = useLanguage()
  const [permission, setPermission] = useState<Permission>(current)
  return (
    <Toggle label={t('Browser notifications')} hint={t(hints[permission])} checked={permission === 'granted'}
      disabled={permission !== 'default'} onChange={() => void Notification.requestPermission().then(setPermission)} />
  )
}
