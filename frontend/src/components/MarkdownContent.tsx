import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'

type Props = { children: string; className?: string }

export default function MarkdownContent({ children, className = '' }: Props) {
  if (!children.trim()) return null
  return <div className={`markdown-content ${className}`.trim()}><ReactMarkdown remarkPlugins={[remarkGfm]}>{children}</ReactMarkdown></div>
}
