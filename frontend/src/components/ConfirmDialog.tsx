import { AlertTriangle } from 'lucide-react'

type Props = {
  open: boolean
  title: string
  message: string
  confirmLabel?: string
  busy?: boolean
  onConfirm: () => void
  onCancel: () => void
}

export default function ConfirmDialog({ open, title, message, confirmLabel = '删除', busy = false, onConfirm, onCancel }: Props) {
  if (!open) return null
  return <div className="dialog-backdrop" role="presentation" onMouseDown={event => { if (event.target === event.currentTarget && !busy) onCancel() }}>
    <section className="confirm-dialog" role="alertdialog" aria-modal="true" aria-labelledby="confirm-dialog-title" aria-describedby="confirm-dialog-message">
      <div className="confirm-dialog-icon"><AlertTriangle size={19} /></div>
      <h2 id="confirm-dialog-title">{title}</h2>
      <p id="confirm-dialog-message">{message}</p>
      <div className="confirm-dialog-actions">
        <button type="button" className="dialog-cancel" onClick={onCancel} disabled={busy}>取消</button>
        <button type="button" className="dialog-confirm" onClick={onConfirm} disabled={busy}>{busy ? '处理中…' : confirmLabel}</button>
      </div>
    </section>
  </div>
}
