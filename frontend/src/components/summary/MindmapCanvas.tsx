import { useEffect, useMemo, useRef, useState } from 'react'
import { Download, Maximize2, Minimize2, Minus, Plus, RotateCcw } from 'lucide-react'

import { Button } from '@/components/ui/Button'
import { useToast } from '@/components/ui/Toast'
import { safeFileName } from '@/lib/saveFile'
import type { MindmapNode } from '@/lib/types'

type Placed = { node: MindmapNode; x: number; y: number; parent?: number }
const WIDTH = 226
const HEIGHT = 80
const STEP_X = 280
const STEP_Y = 112

function layout(root: MindmapNode): { nodes: Placed[]; width: number; height: number } {
  const nodes: Placed[] = []
  let leaf = 0
  let maxDepth = 0
  function visit(node: MindmapNode, depth: number, parent?: number): number {
    const id = nodes.length
    nodes.push({ node, x: depth * STEP_X + 24, y: 0, parent })
    maxDepth = Math.max(maxDepth, depth)
    const children = node.children.map((child) => visit(child, depth + 1, id))
    nodes[id].y = children.length
      ? (nodes[children[0]].y + nodes[children[children.length - 1]].y) / 2
      : leaf++ * STEP_Y + 24
    return id
  }
  visit(root, 0)
  return { nodes, width: maxDepth * STEP_X + WIDTH + 48, height: Math.max(1, leaf) * STEP_Y + 24 }
}

function lines(text: string, limit: number, maxLines: number): string[] {
  const chars = Array.from(text)
  const output: string[] = []
  for (let i = 0; i < chars.length && output.length < maxLines; i += limit) {
    const part = chars.slice(i, i + limit).join('')
    output.push(i + limit < chars.length && output.length === maxLines - 1 ? `${part.slice(0, -1)}…` : part)
  }
  return output
}

export function MindmapCanvas({ root, filename }: { root: MindmapNode; filename: string }) {
  const toast = useToast()
  const { nodes, width, height } = useMemo(() => layout(root), [root])
  const svgRef = useRef<SVGSVGElement>(null)
  const drag = useRef<{ x: number; y: number; left: number; top: number } | null>(null)
  const [scale, setScale] = useState(0.85)
  const [offset, setOffset] = useState({ x: 12, y: 12 })
  const [full, setFull] = useState(false)

  useEffect(() => {
    if (!full) return
    const onKey = (event: KeyboardEvent) => { if (event.key === 'Escape') setFull(false) }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [full])

  const colors = () => {
    const style = getComputedStyle(document.documentElement)
    return {
      background: style.getPropertyValue('--color-surface').trim(),
      card: style.getPropertyValue('--color-elevated').trim(),
      edge: style.getPropertyValue('--color-border-strong').trim(),
      brand: style.getPropertyValue('--color-brand').trim(),
      text: style.getPropertyValue('--color-primary').trim(),
      detail: style.getPropertyValue('--color-secondary').trim(),
    }
  }

  const exportMap = async (format: 'svg' | 'png') => {
    if (!svgRef.current) return
    try {
      const svg = svgRef.current.cloneNode(true) as SVGSVGElement
      const theme = colors()
      svg.setAttribute('xmlns', 'http://www.w3.org/2000/svg')
      svg.setAttribute('width', String(width))
      svg.setAttribute('height', String(height))
      svg.setAttribute('viewBox', `0 0 ${width} ${height}`)
      svg.removeAttribute('style')
      svg.querySelectorAll<SVGElement>('[data-color]').forEach((element) => {
        const key = element.dataset.color as keyof typeof theme
        element.setAttribute(element.tagName.toLowerCase() === 'text' ? 'fill' : element.tagName.toLowerCase() === 'path' ? 'stroke' : 'fill', theme[key])
      })
      const backdrop = document.createElementNS('http://www.w3.org/2000/svg', 'rect')
      backdrop.setAttribute('width', '100%')
      backdrop.setAttribute('height', '100%')
      backdrop.setAttribute('fill', theme.background)
      svg.insertBefore(backdrop, svg.firstChild)
      const content = new XMLSerializer().serializeToString(svg)
      let blob = new Blob([content], { type: 'image/svg+xml;charset=utf-8' })
      if (format === 'png') {
        const source = URL.createObjectURL(blob)
        try {
          const image = new Image()
          image.src = source
          await image.decode()
          const canvas = document.createElement('canvas')
          const ratio = Math.min(2, 8192 / Math.max(width, height))
          canvas.width = Math.round(width * ratio)
          canvas.height = Math.round(height * ratio)
          const ctx = canvas.getContext('2d')
          if (!ctx) throw new Error('浏览器无法创建画布')
          ctx.drawImage(image, 0, 0, canvas.width, canvas.height)
          blob = await new Promise<Blob>((resolve, reject) => canvas.toBlob((output) => output ? resolve(output) : reject(new Error('PNG 导出失败')), 'image/png'))
        } finally {
          URL.revokeObjectURL(source)
        }
      }
      const url = URL.createObjectURL(blob)
      const link = document.createElement('a')
      link.href = url
      link.download = `${safeFileName(filename)}-思维导图.${format}`
      link.click()
      window.setTimeout(() => URL.revokeObjectURL(url), 1000)
    } catch (error) {
      toast.show(error instanceof Error ? error.message : '导出思维导图失败', 'error')
    }
  }

  return (
    <div className={full ? 'fixed inset-0 z-50 flex flex-col bg-canvas p-4' : 'rounded-xl border border-border bg-surface p-2'}>
      <div className="mb-2 flex flex-wrap items-center gap-1">
        <span className="mr-auto text-xs text-muted">拖动浏览 · 滚轮缩放 · {Math.round(scale * 100)}%</span>
        <Button size="sm" variant="ghost" icon={<Minus className="size-4" />} onClick={() => setScale((value) => Math.max(0.3, +(value - 0.15).toFixed(2)))}>缩小</Button>
        <Button size="sm" variant="ghost" icon={<Plus className="size-4" />} onClick={() => setScale((value) => Math.min(2.5, +(value + 0.15).toFixed(2)))}>放大</Button>
        <Button size="sm" variant="ghost" icon={<RotateCcw className="size-4" />} onClick={() => { setScale(0.85); setOffset({ x: 12, y: 12 }) }}>复位</Button>
        <Button size="sm" variant="ghost" icon={full ? <Minimize2 className="size-4" /> : <Maximize2 className="size-4" />} onClick={() => setFull((value) => !value)}>{full ? '退出全屏' : '全屏'}</Button>
        <Button size="sm" variant="secondary" icon={<Download className="size-4" />} onClick={() => void exportMap('png')}>PNG</Button>
        <Button size="sm" variant="secondary" icon={<Download className="size-4" />} onClick={() => void exportMap('svg')}>SVG</Button>
      </div>
      <div
        aria-label="思维导图画布"
        className={`relative overflow-hidden rounded-lg border border-border bg-inset touch-none select-none ${full ? 'min-h-0 flex-1' : 'h-[26rem]'}`}
        style={{ cursor: drag.current ? 'grabbing' : 'grab' }}
        onWheel={(event) => { event.preventDefault(); setScale((value) => Math.min(2.5, Math.max(0.3, +(value + (event.deltaY > 0 ? -0.1 : 0.1)).toFixed(2)))) }}
        onPointerDown={(event) => { drag.current = { x: event.clientX, y: event.clientY, left: offset.x, top: offset.y }; event.currentTarget.setPointerCapture(event.pointerId) }}
        onPointerMove={(event) => { if (drag.current) setOffset({ x: drag.current.left + event.clientX - drag.current.x, y: drag.current.top + event.clientY - drag.current.y }) }}
        onPointerUp={(event) => { drag.current = null; event.currentTarget.releasePointerCapture(event.pointerId) }}
        onPointerCancel={() => { drag.current = null }}
      >
        <svg ref={svgRef} width={width} height={height} viewBox={`0 0 ${width} ${height}`} style={{ position: 'absolute', left: 0, top: 0, transform: `translate(${offset.x}px, ${offset.y}px) scale(${scale})`, transformOrigin: '0 0' }}>
          {nodes.map((placed, index) => {
            if (placed.parent === undefined) return null
            const parent = nodes[placed.parent]
            const x = parent.x + WIDTH
            const y = parent.y + HEIGHT / 2
            return <path key={`edge-${index}`} d={`M${x} ${y} C${x + 30} ${y}, ${placed.x - 30} ${placed.y + HEIGHT / 2}, ${placed.x} ${placed.y + HEIGHT / 2}`} fill="none" stroke="var(--color-border-strong)" strokeWidth="2" data-color="edge" />
          })}
          {nodes.map(({ node, x, y }, index) => (
            <g key={index}>
              <rect x={x} y={y} width={WIDTH} height={HEIGHT} rx="12" fill={index === 0 ? 'var(--color-brand)' : 'var(--color-elevated)'} data-color={index === 0 ? 'brand' : 'card'} />
              {lines(node.title, 16, 2).map((line, part) => <text key={part} x={x + 12} y={y + 25 + part * 18} fontSize="14" fontWeight="600" fill={index === 0 ? 'var(--color-surface)' : 'var(--color-primary)'} data-color={index === 0 ? 'background' : 'text'}>{line}</text>)}
              {node.detail && <text x={x + 12} y={y + 65} fontSize="11" fill={index === 0 ? 'var(--color-surface)' : 'var(--color-secondary)'} data-color={index === 0 ? 'background' : 'detail'}>{lines(node.detail, 31, 1)[0]}</text>}
            </g>
          ))}
        </svg>
      </div>
    </div>
  )
}
