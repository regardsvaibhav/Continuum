import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'

/** Models put <br> inside table cells, where markdown has no line break of its own. All other HTML stays inert text. */
function remarkBr() {
  const walk = (node) => {
    node.children?.forEach((c, i) => {
      if (c.type === 'html' && /^<br\s*\/?>$/i.test(c.value.trim())) node.children[i] = { type: 'break' }
      else walk(c)
    })
  }
  return walk
}

const components = {
  a: ({ node, ...p }) => <a {...p} target="_blank" rel="noreferrer" />,
  table: ({ node, ...p }) => <div className="md-table"><table {...p} /></div>,
}

/** Planner answers. No raw HTML and no images: the text comes from a model. */
export default function Markdown({ children }) {
  return (
    <div className="md">
      <ReactMarkdown remarkPlugins={[remarkGfm, remarkBr]} disallowedElements={['img']} components={components}>
        {children || ''}
      </ReactMarkdown>
    </div>
  )
}
