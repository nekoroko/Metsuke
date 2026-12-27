// src/components/Markdown.tsx — Markdown の描画（表つき）。
//
// react-markdown だけでは表が描けず、1行につながった文字になる。
// remark-gfm を丸ごと入れないのは、表のほかに次の2つも変わるため。
//   - 「161~162円」の ~ が取り消し線になる
//   - 「https://…（本文を取得）」の全角括弧までリンクに含まれる

import ReactMarkdown from 'react-markdown'
import { gfmTableFromMarkdown } from 'mdast-util-gfm-table'
import { gfmTable } from 'micromark-extension-gfm-table'

interface ParserData {
  micromarkExtensions?: unknown[]
  fromMarkdownExtensions?: unknown[]
}

function remarkTable(this: { data: () => unknown }) {
  const data = this.data() as ParserData
  ;(data.micromarkExtensions ??= []).push(gfmTable())
  ;(data.fromMarkdownExtensions ??= []).push(gfmTableFromMarkdown())
}

const PLUGINS = [remarkTable]

export function Markdown({ children }: { children: string }) {
  return <ReactMarkdown remarkPlugins={PLUGINS}>{children}</ReactMarkdown>
}
